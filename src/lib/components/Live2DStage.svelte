<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { Live2DWebGLRenderer } from '../engine/webglRenderer';
	import { Live2DPhysicsEngine } from '../engine/physics';
	import { AudioLipSyncAnalyzer, WebcamFaceTracker } from '../engine/faceTracker';
	import { IPhoneVtsTracker } from '../engine/iphoneTracker';
	import { DeviceGyroTracker } from '../engine/gyroTracker';
	import { AgentDriverEngine } from '../engine/agentDriver';
	import { applyActorView } from '../stage/cast';
	import { findMd3Backdrop } from '../stage/md3Backdrops';
	import GuestActorCanvas from './GuestActorCanvas.svelte';
	import { parseRigManifest } from '../characters/parseRig';
	import type { ParsedRigManifest } from '../characters/types';
	import {
		accessoryPartGeometry,
		accessoryPartId,
		augmentRigManifest
	} from '../accessories/userAccessories';
	import { ObsBridgeSocket, probeObsBridge } from '../bridge/obsBridgeClient';
	import { getOrCreatePresenceId } from '../bridge/presenceId';
	import type { PetElectronAPI } from '../types/petBridge';
	import {
		createDefaultParams,
		EXPRESSION_PRESETS,
		type ParamId,
		type ParamValues
	} from '../types/live2d';
	import {
		decodeParamValues,
		encodeParamValues,
		OBS_FRAME_HEARTBEAT_MS,
		paramsArrayChanged,
		type ObsBridgeMessage
	} from '../types/obsBridge';
	import { studio } from '../stores/studio.svelte';

	let canvasEl: HTMLCanvasElement | null = null;
	let videoEl: HTMLVideoElement | null = null;
	let landmarkCanvasEl = $state<HTMLCanvasElement | null>(null);
	let containerEl: HTMLDivElement | null = null;

	let renderer: Live2DWebGLRenderer | null = null;
	const physics = new Live2DPhysicsEngine();
	const webcamTracker = new WebcamFaceTracker();
	const micAnalyzer = new AudioLipSyncAnalyzer();
	const iphoneTracker = new IPhoneVtsTracker();
	const gyroTracker = new DeviceGyroTracker();

	let obsSocket: ObsBridgeSocket | null = null;
	let agentEngine: AgentDriverEngine | null = null;
	let oscEventSource: EventSource | null = null;
	let presenceTimer: number | null = null;
	let rigAbort: AbortController | null = null;
	let baseManifest: ParsedRigManifest | null = null;
	let loadedAccessorySignature = '';
	let petCursorUnsub: (() => void) | null = null;
	let petActionUnsub: (() => void) | null = null;
	let petLocked = false;
	let petDragging = false;
	let activePinchDist = 0;
	let activePointers = new Map<number, { x: number; y: number }>();

	let rafId = 0;
	let lastTime = 0;
	let demoClock = 0;
	let fpsCounter = 0;
	let fpsStamp = 0;

	// Pointer state
	let pointerTargetX = 0;
	let pointerTargetY = 0;
	let smoothCursorX = 0;
	let smoothCursorY = 0;
	let isDragging = false;
	let dragStartX = 0;
	let dragStartY = 0;
	let panStartX = 0;
	let panStartY = 0;

	// OBS mirror state
	let lastEncodedParams: number[] | null = null;
	let lastObsSendAt = 0;
	let obsMirroredParams: ParamValues | null = null;
	let lastObsFrameReceivedAt = 0;

	// Webcam & Mic lifecycle flags
	let webcamActive = $state(false);
	let webcamError = $state<string | null>(null);

	function drawPrivacyLandmarks() {
		if (!landmarkCanvasEl) return;
		const ctx = landmarkCanvasEl.getContext('2d');
		if (!ctx) return;
		const w = landmarkCanvasEl.width;
		const h = landmarkCanvasEl.height;
		ctx.clearRect(0, 0, w, h);
		if (!webcamActive || !studio.trackingConfig.showLandmarks) return;

		const landmarks = webcamTracker.getLandmarks();
		if (!landmarks.length) return;

		ctx.fillStyle = studio.trackingConfig.privacyMode ? '#0b1020' : 'rgba(11,16,32,0.18)';
		if (studio.trackingConfig.privacyMode) {
			ctx.fillRect(0, 0, w, h);
		}
		ctx.fillStyle = '#38bdf8';
		const mirror = studio.trackingConfig.mirror;
		for (let i = 0; i < landmarks.length; i += 2) {
			const pt = landmarks[i];
			const x = (mirror ? 1 - pt.x : pt.x) * w;
			const y = pt.y * h;
			ctx.fillRect(x - 1, y - 1, 2, 2);
		}
	}

	function getPetApi(): PetElectronAPI | undefined {
		return typeof window !== 'undefined' ? window.petAPI : undefined;
	}

	function computeAccessorySignature(): string {
		return studio.wornAccessories.map((a) => `${a.key}:${a.anchor}:${a.src}`).join('|');
	}

	async function applyAugmentedRig(base: ParsedRigManifest, signal?: AbortSignal) {
		if (!renderer) return;
		const augmented = augmentRigManifest(base, studio.wornAccessories);
		loadedAccessorySignature = computeAccessorySignature();
		await renderer.loadRig(augmented, studio.currentPack.render, signal);
		if (signal?.aborted) return;
		studio.manifest = augmented;
		studio.syncPartStatesFromManifest(augmented);
	}

	async function loadActiveCharacter() {
		if (!renderer) return;
		const pack = studio.currentPack;
		rigAbort?.abort();
		const controller = new AbortController();
		rigAbort = controller;

		studio.loadingRig = true;
		studio.rigError = null;
		try {
			const res = await fetch(pack.rigUrl, { signal: controller.signal });
			if (!res.ok) throw new Error(`Failed to fetch rig (${res.status}): ${pack.rigUrl}`);
			const raw = await res.json();
			if (controller.signal.aborted) return;

			const parsed = parseRigManifest(raw, pack.id, { assetBaseUrl: pack.assetBase });
			baseManifest = parsed;
			await applyAugmentedRig(parsed, controller.signal);
			if (controller.signal.aborted) return;

			physics.reset();
			sendObsStateSync();
			sendAgentCapabilities();
		} catch (err) {
			if ((err as Error)?.name === 'AbortError') return;
			studio.rigError = err instanceof Error ? err.message : String(err);
		} finally {
			if (!controller.signal.aborted) {
				studio.loadingRig = false;
			}
		}
	}

	function sendObsStateSync() {
		if (!obsSocket || studio.isObsMode) return;
		obsSocket.sendState({
			characterId: studio.characterId,
			activeExpressionId: studio.activeExpressionId,
			partStates: studio.partStates,
			physicsConfig: { ...studio.physicsConfig },
			trackingConfig: { ...studio.trackingConfig },
			stageCast: studio.stageCast,
			wornAccessories: studio.wornAccessories,
			head9AxisEnabled: studio.renderOptions.head9AxisEnabled,
			view: {
				zoom: studio.renderOptions.zoom,
				panX: studio.renderOptions.panX,
				panY: studio.renderOptions.panY
			},
			updatedAt: Date.now()
		});
	}

	function sendAgentCapabilities() {
		agentEngine?.notifyCapabilitiesChanged();
	}

	function connectAgentDriver() {
		if (typeof window === 'undefined' || studio.isObsMode) return;
		const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
		const role = studio.viewMode === 'pet' ? 'pet' : 'studio';
		const url = `${proto}//${window.location.host}/ws/agent-driver?role=${role}`;
		agentEngine = new AgentDriverEngine({
			role,
			getCanvas: () => canvasEl,
			getCapabilities: () => ({
				role,
				characterId: studio.characterId,
				availableCharacters: studio.packs.map((p) => p.id),
				expressions: EXPRESSION_PRESETS.map((e) => e.id),
				props: (studio.manifest?.parts ?? [])
					.filter((p) => p.group === 'accessory')
					.map((p) => ({
						id: p.id,
						label: p.name,
						labelZh: p.nameZh,
						visible: studio.partStates[p.id]?.visible ?? p.visible
					})),
				canRecord: typeof MediaRecorder !== 'undefined',
				paused: false
			}),
			onCharacter: (cid) => studio.selectCharacter(cid),
			onExpression: (eid) => studio.applyExpression(eid),
			onProps: (props) => {
				for (const [k, v] of Object.entries(props)) {
					studio.setPartVisible(k, Boolean(v));
				}
			}
		});
		agentEngine.connect(url);
	}

	function handleObsMessage(msg: ObsBridgeMessage) {
		if (msg.type === 'obs:status') {
			studio.obsStatus = msg.status;
		} else if (msg.type === 'state:sync' && studio.isObsMode) {
			if (msg.state.characterId && msg.state.characterId !== studio.characterId) {
				studio.selectCharacter(msg.state.characterId);
			}
			if (msg.state.partStates) {
				studio.partStates = msg.state.partStates;
			}
			if (msg.state.stageCast) {
				studio.stageCast = msg.state.stageCast;
			}
			if (Array.isArray(msg.state.wornAccessories)) {
				studio.wornAccessories = msg.state.wornAccessories;
			}
			if (msg.state.view) {
				studio.renderOptions = {
					...studio.renderOptions,
					zoom: msg.state.view.zoom,
					panX: msg.state.view.panX,
					panY: msg.state.view.panY
				};
			}
		} else if (msg.type === 'frame:params' && studio.isObsMode) {
			obsMirroredParams = decodeParamValues(msg.frame.params, obsMirroredParams ?? undefined);
			lastObsFrameReceivedAt = performance.now();
		}
	}

	async function syncWebcamState() {
		const wantWebcam =
			studio.trackingConfig.mode === 'webcam' && studio.trackingSource === 'webcam' && !studio.isObsMode;
		if (wantWebcam && !webcamTracker.isRunning() && videoEl) {
			webcamError = null;
			try {
				await webcamTracker.start(videoEl, 'Camera access is unavailable.', () => {
					webcamActive = false;
				});
				webcamActive = true;
			} catch (err) {
				webcamActive = false;
				webcamError = err instanceof Error ? err.message : String(err);
				studio.setTrackingMode('cursor');
			}
		} else if (!wantWebcam && webcamTracker.isRunning()) {
			webcamTracker.stop();
			webcamActive = false;
		}
	}

	async function syncMicState() {
		const wantMic = studio.trackingConfig.audioLipSync && !studio.isObsMode;
		if (wantMic && !micAnalyzer.isRunning()) {
			try {
				await micAnalyzer.start(() => {
					studio.trackingConfig = { ...studio.trackingConfig, audioLipSync: false };
				});
			} catch {
				studio.trackingConfig = { ...studio.trackingConfig, audioLipSync: false };
			}
		} else if (!wantMic && micAnalyzer.isRunning()) {
			micAnalyzer.stop();
		}
	}

	function tick(now: number) {
		rafId = requestAnimationFrame(tick);
		if (!renderer) return;

		const dt = lastTime > 0 ? Math.min((now - lastTime) / 1000, 0.05) : 0.016;
		lastTime = now;
		demoClock += dt;

		fpsCounter++;
		if (now - fpsStamp >= 1000) {
			studio.renderFps = Math.round((fpsCounter * 1000) / (now - fpsStamp));
			fpsCounter = 0;
			fpsStamp = now;
		}

		let finalParams: ParamValues;

		if (studio.isObsMode && obsMirroredParams && now - lastObsFrameReceivedAt < 1500) {
			finalParams = obsMirroredParams;
		} else {
			const working: ParamValues = { ...studio.controlParams };
			const mode = studio.trackingConfig.mode;
			let allowAutoBlink = true;

			if (mode === 'cursor') {
				const lerpRate = Math.min(1, dt * 8.5);
				smoothCursorX += (pointerTargetX - smoothCursorX) * lerpRate;
				smoothCursorY += (pointerTargetY - smoothCursorY) * lerpRate;
				working.ParamAngleX = smoothCursorX * 26;
				working.ParamAngleY = smoothCursorY * 20;
				working.ParamAngleZ = -smoothCursorX * 9;
				working.ParamEyeBallX = smoothCursorX * 0.85;
				working.ParamEyeBallY = smoothCursorY * 0.72;
				working.ParamBodyAngleX = smoothCursorX * 8;
				working.ParamBodyAngleZ = -smoothCursorX * 4;
			} else if (mode === 'demo') {
				working.ParamAngleX = Math.sin(demoClock * 1.15) * 18;
				working.ParamAngleY = Math.sin(demoClock * 0.78 + 0.6) * 11;
				working.ParamAngleZ = Math.cos(demoClock * 0.92) * 8;
				working.ParamEyeBallX = Math.sin(demoClock * 1.15 + 0.3) * 0.65;
				working.ParamEyeBallY = Math.sin(demoClock * 0.78 + 0.9) * 0.45;
				working.ParamBodyAngleX = Math.sin(demoClock * 1.15 - 0.25) * 6;
				working.ParamBodyAngleZ = Math.cos(demoClock * 0.92 - 0.2) * 3.5;
			} else if (mode === 'gyro') {
				if (!gyroTracker.isRunning()) {
					void gyroTracker.start();
				}
				const g = gyroTracker.step(dt, studio.trackingConfig.headSensitivity);
				Object.assign(working, g.params);
			} else if (mode === 'webcam') {
				if (studio.trackingSource === 'iphone') {
					const { params, telemetry } = iphoneTracker.step(studio.trackingConfig);
					studio.telemetry = telemetry;
					if (params) {
						Object.assign(working, params);
						allowAutoBlink = false;
					}
				} else if (webcamTracker.isRunning()) {
					const { params, telemetry } = webcamTracker.step(studio.trackingConfig);
					studio.telemetry = telemetry;
					drawPrivacyLandmarks();
					if (params) {
						Object.assign(working, params);
						allowAutoBlink = false;
					}
				}
			}

			if (micAnalyzer.isRunning()) {
				const vol = micAnalyzer.getMouthOpen();
				working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, vol);
			}

			if (studio.speechMouthOverride) {
				for (const [k, v] of Object.entries(studio.speechMouthOverride)) {
					if (typeof v === 'number') {
						working[k as ParamId] = v;
					}
				}
			}

			if (studio.timelineOverride) {
				for (const [k, v] of Object.entries(studio.timelineOverride)) {
					if (typeof v === 'number') {
						working[k as ParamId] = v;
					}
				}
			}

			if (studio.oscOverride) {
				for (const [k, v] of Object.entries(studio.oscOverride)) {
					if (typeof v === 'number') {
						working[k as ParamId] = v;
					}
				}
			}

			if (agentEngine?.sample(working, dt)) {
				if (agentEngine.isControllingEyes()) allowAutoBlink = false;
			}

			finalParams = physics.update(dt, working, studio.physicsConfig, allowAutoBlink);
		}

		// Sync live params back to store (for physics monitors) at ~15Hz to keep reactivity lean
		if (fpsCounter % 4 === 0) {
			studio.liveParams = { ...finalParams };
		}

		const mainView = applyActorView(studio.renderOptions, studio.stageCast.main, {
			...studio.renderOptions
		});
		mainView.backgroundStyle =
			studio.isObsMode || studio.viewMode === 'pet'
				? 'transparent'
				: studio.renderOptions.backgroundStyle;

		renderer.updatePartState(studio.partStates);
		renderer.render(finalParams, mainView);

		// Broadcast to OBS mirror if primary studio
		if (!studio.isObsMode && obsSocket && studio.obsStatus.obsCount > 0) {
			const encoded = encodeParamValues(finalParams);
			if (
				paramsArrayChanged(lastEncodedParams, encoded) ||
				now - lastObsSendAt >= OBS_FRAME_HEARTBEAT_MS
			) {
				lastEncodedParams = encoded;
				lastObsSendAt = now;
				obsSocket.sendFrame({ params: encoded, ts: Date.now() });
			}
		}
	}

	function handlePointerMove(e: PointerEvent) {
		if (studio.viewMode === 'pet' && petDragging) {
			getPetApi()?.dragMove();
			return;
		}
		if (!containerEl) return;
		if (activePointers.has(e.pointerId)) {
			activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
		}
		if (activePointers.size === 2) {
			const pts = Array.from(activePointers.values());
			const dist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
			if (activePinchDist > 0 && dist > 0) {
				const scale = dist / activePinchDist;
				const nextZoom = Math.max(0.35, Math.min(3.5, studio.renderOptions.zoom * scale));
				studio.renderOptions = { ...studio.renderOptions, zoom: nextZoom };
			}
			activePinchDist = dist;
			return;
		}
		const rect = containerEl.getBoundingClientRect();
		if (isDragging) {
			const dx = ((e.clientX - dragStartX) / Math.max(1, rect.width)) * 2;
			const dy = -((e.clientY - dragStartY) / Math.max(1, rect.height)) * 2;
			studio.renderOptions = {
				...studio.renderOptions,
				panX: panStartX + dx,
				panY: panStartY + dy
			};
			return;
		}
		const nx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
		const ny = -(((e.clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1);
		pointerTargetX = Math.max(-1, Math.min(1, nx));
		pointerTargetY = Math.max(-1, Math.min(1, ny));
	}

	function handlePointerDown(e: PointerEvent) {
		const petApi = studio.viewMode === 'pet' ? getPetApi() : undefined;
		if (petApi && e.button === 0 && !petLocked) {
			petDragging = true;
			petApi.startDrag();
			return;
		}
		activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
		if (activePointers.size === 2) {
			const pts = Array.from(activePointers.values());
			activePinchDist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y);
			isDragging = false;
			return;
		}
		if (e.button === 1 || e.button === 0) {
			isDragging = true;
			dragStartX = e.clientX;
			dragStartY = e.clientY;
			panStartX = studio.renderOptions.panX;
			panStartY = studio.renderOptions.panY;
		}
	}

	function handlePointerUp(e?: PointerEvent) {
		if (petDragging) {
			petDragging = false;
			getPetApi()?.endDrag();
		}
		if (e) activePointers.delete(e.pointerId);
		if (activePointers.size < 2) activePinchDist = 0;
		isDragging = false;
	}

	function handleWheel(e: WheelEvent) {
		e.preventDefault();
		const petApi = studio.viewMode === 'pet' ? getPetApi() : undefined;
		if (petApi) {
			petApi.wheelZoom(e.deltaY);
			return;
		}
		const factor = e.deltaY < 0 ? 1.08 : 0.92;
		const nextZoom = Math.max(0.35, Math.min(3.5, studio.renderOptions.zoom * factor));
		studio.renderOptions = { ...studio.renderOptions, zoom: nextZoom };
	}

	function handleContextMenu(e: MouseEvent) {
		const petApi = studio.viewMode === 'pet' ? getPetApi() : undefined;
		if (petApi) {
			e.preventDefault();
			petApi.showContextMenu();
		}
	}

	// React to character switches
	$effect(() => {
		const _id = studio.characterId;
		if (renderer && _id) {
			void loadActiveCharacter();
		}
	});

	// React to webcam / mic config changes
	$effect(() => {
		const _mode = studio.trackingConfig.mode;
		const _src = studio.trackingSource;
		const _mic = studio.trackingConfig.audioLipSync;
		void _mode;
		void _src;
		void _mic;
		void syncWebcamState();
		void syncMicState();
	});

	// React to live Visual Rig Editor pivot/bounds changes
	$effect(() => {
		if (studio.rigEditTick > 0 && renderer && studio.manifest) {
			for (const p of studio.manifest.parts) {
				renderer.updatePartGeometry(p.id, p.bounds, p.pivot);
			}
		}
	});

	// React to worn accessories: reload WebGL2 rig when items/anchors change, or update geometry live on placement drag
	$effect(() => {
		const worn = studio.wornAccessories;
		const sig = computeAccessorySignature();
		if (!renderer || !baseManifest) return;
		if (sig !== loadedAccessorySignature) {
			void applyAugmentedRig(baseManifest);
			sendObsStateSync();
		} else {
			for (const acc of worn) {
				const { bounds, pivot } = accessoryPartGeometry(baseManifest, acc);
				renderer.updatePartGeometry(accessoryPartId(acc.anchor, acc.key), bounds, pivot);
			}
		}
	});

	// Sync multi-character cast changes to OBS mirror
	$effect(() => {
		const _cast = studio.stageCast;
		void _cast;
		sendObsStateSync();
	});

	// Sync Electron Desktop Pet tray state when character/tracking state changes
	$effect(() => {
		const petApi = studio.viewMode === 'pet' ? getPetApi() : undefined;
		if (!petApi) return;
		petApi.syncTrayState({
			characterId: studio.characterId,
			characters: studio.packs.map((p) => ({
				id: p.id,
				name: p.i18n.en.name,
				rigUrl: p.rigUrl
			})),
			webcamActive,
			audioActive: studio.trackingConfig.audioLipSync
		});
	});

	// React to calibrate signal
	$effect(() => {
		if (studio.calibrateTick > 0) {
			webcamTracker.calibrateNeutral();
			iphoneTracker.calibrateNeutral();
			gyroTracker.calibrateNeutral();
		}
	});

	// React to snapshot signal
	$effect(() => {
		if (studio.snapshotTick > 0 && renderer) {
			const dataUrl = renderer.captureSnapshot();
			const a = document.createElement('a');
			a.href = dataUrl;
			a.download = `${studio.characterId}-snapshot.png`;
			a.click();
		}
	});

	onMount(() => {
		if (!canvasEl) return;
		studio.liveCanvasEl = canvasEl;
		renderer = new Live2DWebGLRenderer(canvasEl, {
			onContextRestored: () => void loadActiveCharacter()
		});
		void loadActiveCharacter();

		// Start iPhone SSE listener
		iphoneTracker.subscribe({
			onStatus: (st) => {
				studio.iphoneStatus = st;
			}
		});

		// Connect OBS mirror bridge
		void probeObsBridge().then((st) => {
			if (st) {
				studio.obsStatus = st;
				obsSocket = new ObsBridgeSocket(
					studio.isObsMode ? 'obs' : 'studio',
					handleObsMessage
				);
			}
		});

		// Connect Agent Driver bridge
		connectAgentDriver();

		// Wire Electron Desktop Pet IPC (alpha click-through hit-test, cursor look, tray actions)
		const petApi = getPetApi();
		if (petApi) {
			void petApi.getMainState?.().then((st) => {
				petLocked = Boolean(st?.clickThroughLocked);
			});
			petCursorUnsub = petApi.onCursorTick((tickData) => {
				if (studio.viewMode !== 'pet') return;
				pointerTargetX = Math.max(-1, Math.min(1, tickData.normalized.x));
				pointerTargetY = Math.max(-1, Math.min(1, -tickData.normalized.y));
				if (renderer && !petDragging) {
					const opaque =
						tickData.local.insideBounds &&
						renderer.isOpaqueAtClientPoint(tickData.local.x, tickData.local.y);
					const passthrough = petLocked ? !tickData.ctrlPressed : !opaque;
					petApi.setMousePassthrough(passthrough, petLocked && tickData.ctrlPressed);
				}
			});
			petActionUnsub = petApi.onMainAction((action) => {
				if (action.type === 'select-character') {
					studio.selectCharacter(action.characterId);
				} else if (action.type === 'toggle-webcam') {
					studio.setTrackingMode(studio.trackingConfig.mode === 'webcam' ? 'cursor' : 'webcam');
				} else if (action.type === 'calibrate') {
					studio.calibrateTick += 1;
				} else if (action.type === 'toggle-audio') {
					studio.trackingConfig = {
						...studio.trackingConfig,
						audioLipSync: !studio.trackingConfig.audioLipSync
					};
				} else if (action.type === 'lock-changed') {
					petLocked = action.locked;
				}
			});
		}

		// Connect OSC / VMC SSE stream
		if (typeof EventSource !== 'undefined' && !studio.isObsMode) {
			const es = new EventSource('/api/osc/stream');
			oscEventSource = es;
			es.addEventListener('osc', (ev) => {
				try {
					const parsed = JSON.parse((ev as MessageEvent).data) as { params?: Partial<ParamValues> };
					if (parsed.params) {
						studio.oscOverride = { ...(studio.oscOverride ?? {}), ...parsed.params };
					}
				} catch {
					// Ignore malformed OSC SSE events
				}
			});
		}

		// Presence heartbeat
		const presenceId = getOrCreatePresenceId();
		const beat = async () => {
			try {
				const res = await fetch('/api/presence', {
					method: 'POST',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ id: presenceId })
				});
				if (res.ok) {
					const data = (await res.json()) as { count?: number };
					if (typeof data.count === 'number') studio.presenceCount = data.count;
				}
			} catch {
				// Ignore offline
			}
		};
		void beat();
		presenceTimer = window.setInterval(beat, 20_000);

		fpsStamp = performance.now();
		rafId = requestAnimationFrame(tick);
	});

	onDestroy(() => {
		cancelAnimationFrame(rafId);
		rigAbort?.abort();
		webcamTracker.stop();
		micAnalyzer.stop();
		gyroTracker.stop();
		iphoneTracker.unsubscribe();
		obsSocket?.dispose();
		agentEngine?.dispose();
		agentEngine = null;
		oscEventSource?.close();
		oscEventSource = null;
		petCursorUnsub?.();
		petCursorUnsub = null;
		petActionUnsub?.();
		petActionUnsub = null;
		if (presenceTimer !== null) clearInterval(presenceTimer);
		renderer?.dispose();
		renderer = null;
		if (studio.liveCanvasEl === canvasEl) studio.liveCanvasEl = null;
	});

	const md3BgColor = $derived.by(() => {
		if (studio.isObsMode || studio.viewMode === 'pet') return null;
		if (studio.renderOptions.backgroundStyle !== 'md3') return null;
		return findMd3Backdrop(studio.renderOptions.backgroundColorId)?.color ?? '#141218';
	});

	const bgClass = $derived.by(() => {
		if (
			studio.isObsMode ||
			studio.viewMode === 'pet' ||
			studio.renderOptions.backgroundStyle === 'transparent'
		) {
			return 'bg-transparent';
		}
		if (studio.renderOptions.backgroundStyle === 'chroma') return 'bg-[#00ff00]';
		if (studio.renderOptions.backgroundStyle === 'dark') return 'bg-slate-950';
		if (studio.renderOptions.backgroundStyle === 'md3') return '';
		if (studio.renderOptions.backgroundStyle === 'image') return 'bg-slate-950';
		return studio.darkMode
			? 'bg-gradient-to-br from-slate-950 via-slate-900 to-indigo-950'
			: 'bg-gradient-to-br from-slate-100 via-sky-50 to-indigo-100';
	});
</script>

<div
	bind:this={containerEl}
	class="relative h-full w-full overflow-hidden select-none {bgClass}"
	style={md3BgColor
		? `background-color: ${md3BgColor};`
		: studio.renderOptions.backgroundStyle === 'image' && studio.renderOptions.backgroundImageUrl
			? `background-image: url(${studio.renderOptions.backgroundImageUrl}); background-size: cover; background-position: center;`
			: ''}
	role="application"
	aria-label="Live2D WebGL2 Stage"
	onpointermove={handlePointerMove}
	onpointerdown={handlePointerDown}
	onpointerup={handlePointerUp}
	onpointerleave={handlePointerUp}
	onwheel={handleWheel}
	oncontextmenu={handleContextMenu}
	ondblclick={() => studio.resetView()}
>
	<!-- Multi-character stage guest actors rendered behind/beside main actor -->
	{#each studio.stageCast.guests as guest (guest.key)}
		<GuestActorCanvas {guest} />
	{/each}

	<canvas bind:this={canvasEl} class="relative z-10 h-full w-full block cursor-grab active:cursor-grabbing"></canvas>

	<!-- Hidden video element for MediaPipe webcam capture -->
	<video bind:this={videoEl} class="hidden" playsinline muted></video>

	<!-- Floating Privacy / Landmark preview when webcam is active -->
	{#if webcamActive && !studio.isObsMode}
		<div
			class="pointer-events-none absolute bottom-4 left-4 overflow-hidden rounded-xl border border-white/15 bg-slate-950/80 shadow-2xl backdrop-blur-md"
		>
			<canvas bind:this={landmarkCanvasEl} width="200" height="150" class="block h-[150px] w-[200px]"></canvas>
			<div class="flex items-center justify-between px-2.5 py-1 text-[11px] text-slate-300">
				<span>{studio.trackingConfig.privacyMode ? 'Privacy Mesh' : 'Landmarks'}</span>
				<span class="font-mono text-sky-400">{studio.telemetry.fps} FPS</span>
			</div>
		</div>
	{/if}

	{#if studio.loadingRig && !studio.isObsMode}
		<div
			class="pointer-events-none absolute inset-0 flex items-center justify-center bg-slate-950/35 backdrop-blur-xs"
		>
			<div class="rounded-2xl border border-white/15 bg-slate-900/90 px-5 py-3 text-sm text-slate-100 shadow-xl">
				Loading {studio.currentPack.i18n.en.name}...
			</div>
		</div>
	{/if}

	{#if (studio.rigError || webcamError) && !studio.isObsMode}
		<div
			class="absolute bottom-4 left-1/2 -translate-x-1/2 rounded-xl border border-rose-500/40 bg-rose-950/90 px-4 py-2 text-xs text-rose-100 shadow-lg"
		>
			{studio.rigError ?? webcamError}
		</div>
	{/if}

	{#if !studio.isObsMode}
		<div
			class="pointer-events-none absolute bottom-3 right-3 flex items-center gap-2 rounded-full border border-white/10 bg-slate-950/60 px-3 py-1 text-[11px] text-slate-300 backdrop-blur-md"
		>
			<span class="font-mono">{studio.renderFps} FPS</span>
			<span class="opacity-40">•</span>
			<span>{studio.manifest?.parts.length ?? 0} layers</span>
			<span class="opacity-40">•</span>
			<span>{(studio.renderOptions.zoom * 100).toFixed(0)}%</span>
		</div>
	{/if}
</div>
