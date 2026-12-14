import {
	createDefaultParams,
	createDefaultTrackingConfig,
	EXPRESSION_PRESETS,
	VOWEL_PRESETS,
	type FaceTrackingConfig,
	type IPhoneBridgeStatus,
	type Live2DPartMeta,
	type ParamId,
	type ParamValues,
	type PhysicsConfig,
	type RenderOptions,
	type RigManifest,
	type TrackingMode,
	type TrackingSource,
	type TrackingTelemetry
} from '../types/live2d';
import {
	DEFAULT_CHARACTER_ID,
	findCharacterPack,
	getAllCharacterPacks,
	getCharacterPack,
	loadBackendCharacterPacks,
	subscribeCharacterPacks
} from '../characters/registry';
import type { CharacterId, CharacterPack } from '../characters/types';
import { UNAVAILABLE_OBS_STATUS, type ObsBridgeStatus } from '../types/obsBridge';
import type { AgentStatusResponse } from '../types/agentDriver';
import type { Locale } from '../i18n/translations';

export type InspectorTab =
	| 'expressions'
	| 'params'
	| 'physics'
	| 'layers'
	| 'tracking'
	| 'bridges';

export const DEFAULT_PHYSICS_CONFIG: PhysicsConfig = {
	enabled: true,
	hairStiffness: 1.0,
	hairDamping: 1.0,
	eyeJellyIntensity: 1.0,
	clothIntensity: 1.0,
	earBounce: 1.0,
	bustIntensity: 0.65,
	bustSoftness: 0.5,
	breathEnabled: true,
	breathSpeed: 1.0,
	breathAmp: 1.0,
	autoBlink: true,
	blinkInterval: 3.6,
	ledPulse: true
};

export const DEFAULT_RENDER_OPTIONS: RenderOptions = {
	showMeshWireframe: false,
	showPivots: false,
	showBounds: false,
	head9AxisEnabled: true,
	backgroundStyle: 'studio',
	backgroundImageUrl: null,
	backgroundColorId: null,
	zoom: 1.0,
	panX: 0,
	panY: 0
};

export class StudioState {
	packs = $state<readonly CharacterPack[]>(getAllCharacterPacks());
	characterId = $state<CharacterId>(DEFAULT_CHARACTER_ID);
	manifest = $state<RigManifest | null>(null);
	loadingRig = $state(false);
	rigError = $state<string | null>(null);

	// Control parameters (pre-physics) and live rendered parameters (post-physics)
	controlParams = $state<ParamValues>(createDefaultParams());
	liveParams = $state<ParamValues>(createDefaultParams());

	activeExpressionId = $state<string>('default');
	activeVowelId = $state<string>('REST');

	physicsConfig = $state<PhysicsConfig>({ ...DEFAULT_PHYSICS_CONFIG });
	trackingConfig = $state<FaceTrackingConfig>(createDefaultTrackingConfig());
	trackingSource = $state<TrackingSource>('webcam');
	renderOptions = $state<RenderOptions>({ ...DEFAULT_RENDER_OPTIONS });

	partStates = $state<Record<string, { visible: boolean; opacity: number }>>({});
	previewPart = $state<Live2DPartMeta | null>(null);

	telemetry = $state<TrackingTelemetry>({
		active: false,
		fps: 0,
		faceDetected: false,
		confidence: 0,
		headYaw: 0,
		headPitch: 0,
		headRoll: 0,
		jawOpen: 0,
		eyeBlinkL: 0,
		eyeBlinkR: 0
	});

	iphoneStatus = $state<IPhoneBridgeStatus>({
		connected: false,
		receiving: false,
		iphoneIp: '',
		iphonePort: 21412,
		listenPort: 0,
		pps: 0,
		pcIps: [],
		lastError: null
	});

	obsStatus = $state<ObsBridgeStatus>({ ...UNAVAILABLE_OBS_STATUS });
	agentStatus = $state<AgentStatusResponse | null>(null);
	backendOnline = $state(false);
	presenceCount = $state(1);

	inspectorTab = $state<InspectorTab>('expressions');
	inspectorOpen = $state(true);
	darkMode = $state(true);
	locale = $state<Locale>('en');
	isObsMode = $state(false);
	renderFps = $state(0);

	// Incrementing signals for stage actions
	calibrateTick = $state(0);
	snapshotTick = $state(0);

	readonly currentPack = $derived.by(() => {
		return findCharacterPack(this.characterId) ?? getCharacterPack(DEFAULT_CHARACTER_ID);
	});

	private unsubPacks: (() => void) | null = null;

	constructor() {
		this.unsubPacks = subscribeCharacterPacks(() => {
			this.packs = getAllCharacterPacks();
		});
	}

	async initFromBackend(): Promise<void> {
		try {
			const healthRes = await fetch('/api/health');
			this.backendOnline = healthRes.ok;
		} catch {
			this.backendOnline = false;
		}
		if (this.backendOnline) {
			await loadBackendCharacterPacks();
			this.packs = getAllCharacterPacks();
		}
	}

	selectCharacter(id: string): void {
		const pack = findCharacterPack(id);
		if (!pack) return;
		this.characterId = pack.id;
	}

	setParam(id: ParamId, value: number): void {
		this.controlParams[id] = value;
	}

	applyExpression(expressionId: string): void {
		const preset = EXPRESSION_PRESETS.find((e) => e.id === expressionId);
		if (!preset) return;
		this.activeExpressionId = preset.id;
		for (const [k, v] of Object.entries(preset.params)) {
			if (typeof v === 'number') {
				this.controlParams[k as ParamId] = v;
			}
		}
	}

	applyVowel(vowelId: string): void {
		const preset = VOWEL_PRESETS.find((v) => v.id === vowelId);
		if (!preset) return;
		this.activeVowelId = preset.id;
		for (const [k, v] of Object.entries(preset.params)) {
			if (typeof v === 'number') {
				this.controlParams[k as ParamId] = v;
			}
		}
	}

	setTrackingMode(mode: TrackingMode): void {
		this.trackingConfig = { ...this.trackingConfig, mode };
	}

	resetParams(): void {
		this.controlParams = createDefaultParams();
		this.activeExpressionId = 'default';
		this.activeVowelId = 'REST';
	}

	resetView(): void {
		this.renderOptions = {
			...this.renderOptions,
			zoom: 1.0,
			panX: 0,
			panY: 0
		};
	}

	syncPartStatesFromManifest(manifest: RigManifest): void {
		const next: Record<string, { visible: boolean; opacity: number }> = {};
		for (const part of manifest.parts) {
			next[part.id] = { visible: part.visible, opacity: part.opacity };
		}
		this.partStates = next;
	}

	setPartVisible(partId: string, visible: boolean): void {
		const prev = this.partStates[partId] ?? { visible: true, opacity: 1 };
		this.partStates = {
			...this.partStates,
			[partId]: { ...prev, visible }
		};
	}

	setPartOpacity(partId: string, opacity: number): void {
		const prev = this.partStates[partId] ?? { visible: true, opacity: 1 };
		this.partStates = {
			...this.partStates,
			[partId]: { ...prev, opacity }
		};
	}

	dispose(): void {
		this.unsubPacks?.();
		this.unsubPacks = null;
	}
}

export const studio = new StudioState();
