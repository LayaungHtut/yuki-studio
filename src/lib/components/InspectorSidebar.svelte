<script lang="ts">
	import {
		Activity,
		Bot,
		Copy,
		Download,
		Eye,
		EyeOff,
		Film,
		Layers,
		Package,
		Plug,
		Radio,
		RotateCcw,
		Sliders,
		Smile,
		Users,
		Volume2,
		Wind,
		Wrench,
		X
	} from 'lucide-svelte';
	import {
		EXPRESSION_PRESETS,
		PARAM_DEFINITIONS,
		VOWEL_PRESETS,
		type ParamGroupId
	} from '../types/live2d';
	import { buildObsTransparentUrl } from '../types/obsBridge';
	import { t } from '../i18n/translations';
	import { studio, type InspectorTab } from '../stores/studio.svelte';
	import CastTab from './CastTab.svelte';
	import SpeechTab from './SpeechTab.svelte';
	import ExtensionsTab from './ExtensionsTab.svelte';
	import HeadDirectionPad from './HeadDirectionPad.svelte';
	import LookPresetBar from './LookPresetBar.svelte';
	import RigEditorTab from './RigEditorTab.svelte';
	import VtuberAiTab from './VtuberAiTab.svelte';
	import TimelineTab from './TimelineTab.svelte';

	let paramSearch = $state('');
	let paramGroup = $state<ParamGroupId | 'all'>('all');
	let layerSearch = $state('');
	let iphoneIp = $state('');
	let iphonePort = $state(21412);
	let iphoneMsg = $state<string | null>(null);
	let obsLockView = $state(false);
	let copiedObs = $state(false);
	let lightboxZoom = $state(150);
	let lightboxDark = $state(true);
	let petLaunchMsg = $state<string | null>(null);
	let oscRunning = $state(false);
	let oscPort = $state(39539);

	async function toggleOscBridge() {
		const endpoint = oscRunning ? '/api/osc/stop' : '/api/osc/start';
		const res = await fetch(endpoint, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ port: Number(oscPort) || 39539 })
		}).catch(() => null);
		if (res?.ok) {
			const data = await res.json();
			oscRunning = Boolean(data.status?.running);
		}
	}

	async function launchNativePet() {
		petLaunchMsg = null;
		try {
			const url = `${window.location.origin}${window.location.pathname}?pet=1&char=${encodeURIComponent(studio.characterId)}`;
			const res = await fetch('/api/pet/launch', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ url })
			});
			const data = await res.json();
			petLaunchMsg = data.ok ? 'Launched Electron Desktop Pet!' : (data.error ?? 'Failed to launch');
		} catch (err) {
			petLaunchMsg = err instanceof Error ? err.message : String(err);
		}
	}

	const tabs: { id: InspectorTab; label: string; icon: typeof Smile }[] = [
		{ id: 'expressions', label: 'Mood', icon: Smile },
		{ id: 'params', label: 'Params', icon: Sliders },
		{ id: 'physics', label: 'Phys', icon: Wind },
		{ id: 'layers', label: 'Layers', icon: Layers },
		{ id: 'rig', label: 'Rig', icon: Wrench },
		{ id: 'cast', label: 'Cast', icon: Users },
		{ id: 'speech', label: 'TTS', icon: Volume2 },
		{ id: 'ai', label: 'AI', icon: Bot },
		{ id: 'timeline', label: 'Anim', icon: Film },
		{ id: 'tracking', label: 'Track', icon: Activity },
		{ id: 'extensions', label: 'Pkgs', icon: Package },
		{ id: 'bridges', label: 'Export', icon: Plug }
	];

	const filteredParams = $derived.by(() => {
		const q = paramSearch.trim().toLowerCase();
		return PARAM_DEFINITIONS.filter((p) => {
			if (paramGroup !== 'all' && p.group !== paramGroup) return false;
			if (!q) return true;
			return (
				p.id.toLowerCase().includes(q) ||
				p.label.toLowerCase().includes(q) ||
				p.labelZh.toLowerCase().includes(q)
			);
		});
	});

	const filteredParts = $derived.by(() => {
		const parts = studio.manifest?.parts ?? [];
		const q = layerSearch.trim().toLowerCase();
		if (!q) return [...parts].reverse();
		return [...parts]
			.reverse()
			.filter(
				(p) =>
					p.id.toLowerCase().includes(q) ||
					p.name.toLowerCase().includes(q) ||
					p.nameZh.toLowerCase().includes(q) ||
					p.group.toLowerCase().includes(q)
			);
	});

	const obsUrl = $derived.by(() => {
		if (typeof window === 'undefined') return '';
		return buildObsTransparentUrl({
			origin: window.location.origin,
			pathname: window.location.pathname,
			characterId: studio.characterId,
			lockView: obsLockView,
			view: {
				zoom: studio.renderOptions.zoom,
				panX: studio.renderOptions.panX,
				panY: studio.renderOptions.panY
			}
		});
	});

	async function copyObsUrl() {
		try {
			await navigator.clipboard.writeText(obsUrl);
			copiedObs = true;
			setTimeout(() => (copiedObs = false), 1800);
		} catch {
			// Ignore clipboard failures
		}
	}

	async function connectIphone() {
		iphoneMsg = null;
		try {
			const res = await fetch('/api/iphone/connect', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ ip: iphoneIp.trim(), port: Number(iphonePort) || 21412 })
			});
			const data = await res.json();
			if (!data.ok) {
				iphoneMsg = data.error ?? 'Connection failed';
			} else {
				studio.trackingSource = 'iphone';
				studio.setTrackingMode('webcam');
				iphoneMsg = 'Connected — waiting for VTS UDP packets';
			}
		} catch (err) {
			iphoneMsg = err instanceof Error ? err.message : String(err);
		}
	}

	async function disconnectIphone() {
		await fetch('/api/iphone/disconnect', { method: 'POST' }).catch(() => {});
		iphoneMsg = 'Disconnected';
	}

	async function testAgentTrigger(expression: string) {
		await fetch('/api/agent/state', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ state: 'speaking', expression })
		}).catch(() => {});
	}
</script>

<aside
	class="flex h-full w-84 shrink-0 flex-col border-l backdrop-blur-xl transition-colors {studio.darkMode
		? 'border-white/10 bg-slate-950/90 text-slate-100'
		: 'border-slate-200 bg-white/95 text-slate-900'}"
>
	<!-- Tab Strip -->
	<div
		class="grid grid-cols-6 gap-0.5 border-b p-1.5 {studio.darkMode
			? 'border-white/10'
			: 'border-slate-200'}"
	>
		{#each tabs as tab (tab.id)}
			{@const Icon = tab.icon}
			<button
				type="button"
				onclick={() => (studio.inspectorTab = tab.id)}
				class="flex flex-col items-center gap-0.5 rounded-lg py-1.5 text-[10px] font-medium transition {studio.inspectorTab ===
				tab.id
					? 'bg-sky-500/20 text-sky-400'
					: 'opacity-65 hover:bg-white/5 hover:opacity-100'}"
			>
				<Icon class="h-3.5 w-3.5" />
				<span>{t(studio.locale, `tab_${tab.id}`)}</span>
			</button>
		{/each}
	</div>

	<!-- Tab Content -->
	<div class="flex-1 overflow-y-auto p-3 space-y-4">
		{#if studio.inspectorTab === 'expressions'}
			<div>
				<div class="mb-2 flex items-center justify-between">
					<h3 class="text-xs font-semibold uppercase tracking-wider opacity-60">Expressions</h3>
					<button
						type="button"
						onclick={() => studio.resetParams()}
						class="flex items-center gap-1 text-[11px] text-sky-400 hover:underline"
					>
						<RotateCcw class="h-3 w-3" /> Reset
					</button>
				</div>
				<div class="grid grid-cols-2 gap-1.5">
					{#each EXPRESSION_PRESETS as preset (preset.id)}
						<button
							type="button"
							onclick={() => studio.applyExpression(preset.id)}
							class="flex items-center gap-2 rounded-xl border px-2.5 py-2 text-left text-xs transition {studio.activeExpressionId ===
							preset.id
								? 'border-sky-400/60 bg-sky-500/15 font-semibold text-sky-300'
								: studio.darkMode
									? 'border-white/10 bg-slate-900/60 hover:bg-slate-800/80'
									: 'border-slate-200 bg-slate-50 hover:bg-slate-100'}"
						>
							<span class="h-2.5 w-2.5 shrink-0 rounded-full" style="background-color: {preset.accent}"
							></span>
							<span class="truncate">{preset.name}</span>
						</button>
					{/each}
				</div>
			</div>

			<div>
				<h3 class="mb-2 text-xs font-semibold uppercase tracking-wider opacity-60">
					AIUEO Visemes
				</h3>
				<div class="grid grid-cols-6 gap-1">
					{#each VOWEL_PRESETS as vowel (vowel.id)}
						<button
							type="button"
							onclick={() => studio.applyVowel(vowel.id)}
							class="flex flex-col items-center rounded-lg border py-1.5 text-xs transition {studio.activeVowelId ===
							vowel.id
								? 'border-sky-400 bg-sky-500/20 font-semibold text-sky-300'
								: studio.darkMode
									? 'border-white/10 bg-slate-900/60 hover:bg-slate-800'
									: 'border-slate-200 bg-slate-50 hover:bg-slate-100'}"
						>
							<span>{vowel.label}</span>
							<span class="text-[10px] opacity-55">{vowel.kana}</span>
						</button>
					{/each}
				</div>
			</div>

			<div>
				<h3 class="mb-2 text-xs font-semibold uppercase tracking-wider opacity-60">Stage Backdrop</h3>
				<div class="grid grid-cols-4 gap-1.5">
					{#each ['studio', 'dark', 'chroma', 'transparent'] as bg (bg)}
						<button
							type="button"
							onclick={() =>
								(studio.renderOptions = {
									...studio.renderOptions,
									backgroundStyle: bg as 'studio' | 'dark' | 'chroma' | 'transparent'
								})}
							class="rounded-lg border py-1.5 text-[11px] capitalize transition {studio.renderOptions
								.backgroundStyle === bg
								? 'border-sky-400 bg-sky-500/20 text-sky-300 font-medium'
								: studio.darkMode
									? 'border-white/10 bg-slate-900/60'
									: 'border-slate-200 bg-slate-50'}"
						>
							{bg}
						</button>
					{/each}
				</div>
			</div>

			<HeadDirectionPad />
			<LookPresetBar />
		{:else if studio.inspectorTab === 'params'}
			<div class="space-y-2">
				<input
					type="text"
					bind:value={paramSearch}
					placeholder="Filter parameters..."
					class="w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none {studio.darkMode
						? 'border-white/10 bg-slate-900 text-slate-100'
						: 'border-slate-200 bg-slate-50 text-slate-900'}"
				/>
				<div class="flex flex-wrap gap-1">
					{#each ['all', 'head', 'eyes', 'brows', 'mouth', 'body', 'physics'] as g (g)}
						<button
							type="button"
							onclick={() => (paramGroup = g as ParamGroupId | 'all')}
							class="rounded-md px-2 py-0.5 text-[10px] capitalize {paramGroup === g
								? 'bg-sky-500 text-white'
								: studio.darkMode
									? 'bg-slate-800 text-slate-300'
									: 'bg-slate-200 text-slate-700'}"
						>
							{g}
						</button>
					{/each}
				</div>
			</div>

			<div class="space-y-2.5">
				{#each filteredParams as def (def.id)}
					{@const val = def.readOnlyPhysics ? studio.liveParams[def.id] : studio.controlParams[def.id]}
					<div class="space-y-1">
						<div class="flex items-center justify-between text-[11px]">
							<span class="truncate font-medium">{def.label}</span>
							<span class="font-mono opacity-65">
								{val.toFixed(def.step >= 0.5 ? 1 : 2)}{def.unit ?? ''}
							</span>
						</div>
						<input
							type="range"
							min={def.min}
							max={def.max}
							step={def.step}
							value={val}
							disabled={def.readOnlyPhysics}
							oninput={(e) =>
								studio.setParam(def.id, Number((e.currentTarget as HTMLInputElement).value))}
							class="h-1.5 w-full accent-sky-500 {def.readOnlyPhysics ? 'opacity-50' : ''}"
						/>
					</div>
				{/each}
			</div>
		{:else if studio.inspectorTab === 'physics'}
			<div class="space-y-3 text-xs">
				<label class="flex items-center justify-between">
					<span class="font-medium">Physics3 Simulation</span>
					<input type="checkbox" bind:checked={studio.physicsConfig.enabled} class="accent-sky-500" />
				</label>
				<label class="flex items-center justify-between">
					<span>Auto Blink</span>
					<input type="checkbox" bind:checked={studio.physicsConfig.autoBlink} class="accent-sky-500" />
				</label>
				<label class="flex items-center justify-between">
					<span>Breathing</span>
					<input
						type="checkbox"
						bind:checked={studio.physicsConfig.breathEnabled}
						class="accent-sky-500"
					/>
				</label>
				<label class="flex items-center justify-between">
					<span>Cat-Ear LED Pulse</span>
					<input type="checkbox" bind:checked={studio.physicsConfig.ledPulse} class="accent-sky-500" />
				</label>

				{#each [
					{ key: 'hairStiffness', label: 'Hair Stiffness', min: 0.2, max: 2.0, step: 0.05 },
					{ key: 'hairDamping', label: 'Hair Damping', min: 0.2, max: 2.0, step: 0.05 },
					{ key: 'eyeJellyIntensity', label: 'Eye Jelly', min: 0, max: 2.0, step: 0.05 },
					{ key: 'clothIntensity', label: 'Cloth & Skirt', min: 0, max: 2.0, step: 0.05 },
					{ key: 'earBounce', label: 'Ear Bounce', min: 0, max: 2.0, step: 0.05 },
					{ key: 'bustIntensity', label: 'Bust Physics', min: 0, max: 1.5, step: 0.05 }
				] as item (item.key)}
					<div class="space-y-1">
						<div class="flex justify-between text-[11px]">
							<span>{item.label}</span>
							<span class="font-mono opacity-65">
								{Number(studio.physicsConfig[item.key as keyof typeof studio.physicsConfig]).toFixed(2)}
							</span>
						</div>
						<input
							type="range"
							min={item.min}
							max={item.max}
							step={item.step}
							value={Number(studio.physicsConfig[item.key as keyof typeof studio.physicsConfig])}
							oninput={(e) => {
								studio.physicsConfig = {
									...studio.physicsConfig,
									[item.key]: Number((e.currentTarget as HTMLInputElement).value)
								};
							}}
							class="h-1.5 w-full accent-sky-500"
						/>
					</div>
				{/each}
			</div>
		{:else if studio.inspectorTab === 'layers'}
			<div class="space-y-2">
				<input
					type="text"
					bind:value={layerSearch}
					placeholder="Filter {studio.manifest?.parts.length ?? 0} layers..."
					class="w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none {studio.darkMode
						? 'border-white/10 bg-slate-900 text-slate-100'
						: 'border-slate-200 bg-slate-50 text-slate-900'}"
				/>
				<div class="space-y-1">
					{#each filteredParts as part (part.id)}
						{@const st = studio.partStates[part.id] ?? { visible: part.visible, opacity: part.opacity }}
						<div
							class="flex items-center gap-2 rounded-lg border px-2 py-1.5 text-xs {studio.darkMode
								? 'border-white/5 bg-slate-900/60'
								: 'border-slate-200 bg-slate-50'}"
						>
							<button
								type="button"
								onclick={() => studio.setPartVisible(part.id, !st.visible)}
								class="opacity-70 hover:opacity-100"
							>
								{#if st.visible}
									<Eye class="h-3.5 w-3.5 text-sky-400" />
								{:else}
									<EyeOff class="h-3.5 w-3.5 opacity-40" />
								{/if}
							</button>
							<button
								type="button"
								onclick={() => (studio.previewPart = part)}
								class="flex-1 truncate text-left hover:text-sky-400"
								title="Click to inspect RGBA texture"
							>
								<div class="truncate font-medium">{part.name}</div>
								<div class="truncate text-[10px] opacity-50">z:{part.zIndex} · {part.id}</div>
							</button>
							<input
								type="range"
								min="0"
								max="1"
								step="0.05"
								value={st.opacity}
								oninput={(e) =>
									studio.setPartOpacity(part.id, Number((e.currentTarget as HTMLInputElement).value))}
								class="w-14 accent-sky-500"
							/>
						</div>
					{/each}
				</div>
			</div>
		{:else if studio.inspectorTab === 'tracking'}
			<div class="space-y-3 text-xs">
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="flex items-center justify-between">
						<span class="font-semibold">Webcam (MediaPipe ARKit 52)</span>
						<button
							type="button"
							onclick={() => (studio.calibrateTick += 1)}
							class="rounded-md bg-sky-500/20 px-2 py-0.5 text-[11px] text-sky-300 hover:bg-sky-500/30"
						>
							Calibrate Neutral
						</button>
					</div>
					<label class="flex items-center justify-between">
						<span>Privacy Mode (hide raw video)</span>
						<input
							type="checkbox"
							bind:checked={studio.trackingConfig.privacyMode}
							class="accent-sky-500"
						/>
					</label>
					<label class="flex items-center justify-between">
						<span>Mirror Horizontal</span>
						<input
							type="checkbox"
							bind:checked={studio.trackingConfig.mirror}
							class="accent-sky-500"
						/>
					</label>
					<div class="grid grid-cols-3 gap-1 pt-1 font-mono text-[10px] opacity-75">
						<div>Yaw: {studio.telemetry.headYaw.toFixed(1)}°</div>
						<div>Pitch: {studio.telemetry.headPitch.toFixed(1)}°</div>
						<div>Roll: {studio.telemetry.headRoll.toFixed(1)}°</div>
					</div>
				</div>

				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="flex items-center justify-between">
						<span class="font-semibold">iPhone VTS UDP Bridge</span>
						<span
							class="text-[10px] {studio.iphoneStatus.receiving
								? 'text-emerald-400'
								: 'opacity-50'}"
						>
							{studio.iphoneStatus.receiving ? `${studio.iphoneStatus.pps} pps` : 'Idle'}
						</span>
					</div>
					<div class="flex gap-1.5">
						<input
							type="text"
							bind:value={iphoneIp}
							placeholder="iPhone LAN IP (e.g. 192.168.1.42)"
							class="flex-1 rounded-lg border border-white/10 bg-slate-950 px-2 py-1 text-xs"
						/>
						<input
							type="number"
							bind:value={iphonePort}
							class="w-16 rounded-lg border border-white/10 bg-slate-950 px-2 py-1 text-xs"
						/>
					</div>
					<div class="flex gap-1.5">
						<button
							type="button"
							onclick={connectIphone}
							class="flex-1 rounded-lg bg-violet-500 py-1.5 text-xs font-medium text-white hover:bg-violet-400"
						>
							Connect
						</button>
						<button
							type="button"
							onclick={disconnectIphone}
							class="rounded-lg border border-white/10 px-2.5 py-1.5 text-xs hover:bg-white/10"
						>
							Stop
						</button>
					</div>
					{#if iphoneMsg}
						<p class="text-[11px] text-sky-300">{iphoneMsg}</p>
					{/if}
					{#if studio.iphoneStatus.pcIps.length > 0}
						<p class="text-[10px] opacity-55">
							PC LAN IPs: {studio.iphoneStatus.pcIps.join(', ')} (UDP {studio.iphoneStatus
								.listenPort || 11125})
						</p>
					{/if}
				</div>
			</div>
		{:else if studio.inspectorTab === 'bridges'}
			<div class="space-y-3 text-xs">
				<!-- Backend & Presence -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-1.5">
					<div class="flex items-center justify-between">
						<span class="font-semibold">Python FastAPI Backend</span>
						<span class={studio.backendOnline ? 'text-emerald-400' : 'text-amber-400'}>
							{studio.backendOnline ? 'Online' : 'Offline'}
						</span>
					</div>
					<div class="flex justify-between text-[11px] opacity-70">
						<span>Active Studio Sessions</span>
						<span class="font-mono">{studio.presenceCount}</span>
					</div>
					<div class="flex justify-between text-[11px] opacity-70">
						<span>Discovered Characters</span>
						<span class="font-mono">{studio.packs.length}</span>
					</div>
				</div>

				<!-- OBS Mirror -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="flex items-center justify-between">
						<span class="flex items-center gap-1.5 font-semibold">
							<Radio class="h-3.5 w-3.5 text-sky-400" /> OBS Mirror Bridge
						</span>
						<span class="font-mono text-[10px] opacity-70">
							{studio.obsStatus.obsCount} OBS connected
						</span>
					</div>
					<label class="flex items-center justify-between text-[11px]">
						<span>Lock Current Zoom & Pan</span>
						<input type="checkbox" bind:checked={obsLockView} class="accent-sky-500" />
					</label>
					<div class="truncate rounded-lg bg-slate-950 px-2 py-1.5 font-mono text-[10px] opacity-80">
						{obsUrl}
					</div>
					<button
						type="button"
						onclick={copyObsUrl}
						class="flex w-full items-center justify-center gap-1.5 rounded-lg bg-sky-500 py-1.5 font-medium text-white hover:bg-sky-400"
					>
						<Copy class="h-3.5 w-3.5" />
						<span>{copiedObs ? 'Copied OBS URL!' : 'Copy OBS Browser Source URL'}</span>
					</button>
				</div>

				<!-- Agent Driver -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="font-semibold">AI Agent Driver (`/api/agent/*`)</div>
					<p class="text-[11px] opacity-65">
						Drive Yuki Studio from MCP, Gemini Live, or curl via FastAPI WebSocket.
					</p>
					<div class="grid grid-cols-3 gap-1">
						<button
							type="button"
							onclick={() => testAgentTrigger('happy')}
							class="rounded-lg border border-white/10 py-1 text-[11px] hover:bg-white/10"
						>
							Test Happy
						</button>
						<button
							type="button"
							onclick={() => testAgentTrigger('amused')}
							class="rounded-lg border border-white/10 py-1 text-[11px] hover:bg-white/10"
						>
							Test Wink
						</button>
						<button
							type="button"
							onclick={() => testAgentTrigger('default')}
							class="rounded-lg border border-white/10 py-1 text-[11px] hover:bg-white/10"
						>
							Neutral
						</button>
					</div>
				</div>

				<!-- FastAPI Pro Export Pipeline -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="font-semibold">Pro Export Pipeline (Python FastAPI)</div>
					<a
						href="/api/export/psd/{studio.characterId}"
						download="{studio.characterId}-live2d.psd"
						class="flex w-full items-center justify-center gap-1.5 rounded-lg bg-indigo-500 py-1.5 font-semibold text-white hover:bg-indigo-400"
					>
						<Download class="h-3.5 w-3.5" />
						<span>Download Layered PSD (.psd)</span>
					</a>
					<a
						href="/api/export/cubism-kit/{studio.characterId}"
						download="{studio.characterId}-cubism-kit.zip"
						class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-indigo-400/50 bg-indigo-500/15 py-1.5 font-medium text-indigo-300 hover:bg-indigo-500/25"
					>
						<Download class="h-3.5 w-3.5" />
						<span>Cubism / VTS Kit ZIP (PSD + Parts)</span>
					</a>
					<a
						href="/api/export/character-zip/{studio.characterId}"
						download="{studio.characterId}-rig.zip"
						class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 py-1.5 font-medium text-sky-300 hover:bg-sky-500/25"
					>
						<Download class="h-3.5 w-3.5" />
						<span>Raw Rig Assets ZIP</span>
					</a>
				</div>

				<!-- Native Desktop Pet Overlay -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="font-semibold">Desktop Pet Overlay</div>
					<button
						type="button"
						onclick={launchNativePet}
						class="w-full rounded-lg border border-emerald-500/40 bg-emerald-500/15 py-1.5 font-medium text-emerald-300 hover:bg-emerald-500/25"
					>
						Pop Out Native Desktop Pet (Electron)
					</button>
					{#if petLaunchMsg}
						<p class="text-[10px] text-sky-300">{petLaunchMsg}</p>
					{/if}
				</div>

				<!-- OSC / VMC UDP Bridge -->
				<div class="rounded-xl border border-white/10 bg-slate-900/50 p-2.5 space-y-2">
					<div class="flex items-center justify-between">
						<span class="font-semibold">OSC / VMC UDP Bridge</span>
						<span class="text-[10px] {oscRunning ? 'text-emerald-400' : 'opacity-55'}">
							{oscRunning ? `Listening :${oscPort}` : 'Idle'}
						</span>
					</div>
					<div class="flex gap-1.5">
						<input type="number" bind:value={oscPort} class="w-20 rounded-lg border border-white/10 bg-slate-950 px-2 py-1 text-xs" />
						<button
							type="button"
							onclick={toggleOscBridge}
							class="flex-1 rounded-lg py-1 font-medium {oscRunning
								? 'bg-rose-500/20 text-rose-300'
								: 'bg-sky-500 text-white hover:bg-sky-400'}"
						>
							{oscRunning ? 'Stop OSC' : 'Start VMC/OSC Listener'}
						</button>
					</div>
				</div>
			</div>
		{:else if studio.inspectorTab === 'rig'}
			<RigEditorTab />
		{:else if studio.inspectorTab === 'cast'}
			<CastTab />
		{:else if studio.inspectorTab === 'speech'}
			<SpeechTab />
		{:else if studio.inspectorTab === 'ai'}
			<VtuberAiTab />
		{:else if studio.inspectorTab === 'timeline'}
			<TimelineTab />
		{:else if studio.inspectorTab === 'extensions'}
			<ExtensionsTab />
		{/if}
	</div>
</aside>

<!-- Layer RGBA Zoom Lightbox Modal -->
{#if studio.previewPart}
	{@const part = studio.previewPart}
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div
		class="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm"
		onclick={() => (studio.previewPart = null)}
	>
		<div
			class="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-white/15 bg-slate-900 text-slate-100 shadow-2xl"
			onclick={(e) => e.stopPropagation()}
		>
			<div class="flex items-center justify-between border-b border-white/10 px-4 py-3">
				<div>
					<div class="text-sm font-semibold">{part.name}</div>
					<div class="text-[11px] opacity-60">
						{part.id} · z:{part.zIndex} · {part.bounds.w}×{part.bounds.h}px
					</div>
				</div>
				<div class="flex items-center gap-2">
					<input type="range" min="50" max="400" step="10" bind:value={lightboxZoom} class="w-24 accent-sky-500" />
					<span class="w-10 font-mono text-xs">{lightboxZoom}%</span>
					<button
						type="button"
						onclick={() => (lightboxDark = !lightboxDark)}
						class="rounded-lg border border-white/15 px-2 py-1 text-xs"
					>
						{lightboxDark ? 'Dark BG' : 'Light BG'}
					</button>
					<a
						href={part.src}
						download="{part.id}.png"
						class="rounded-lg bg-sky-500/20 p-1.5 text-sky-300 hover:bg-sky-500/30"
					>
						<Download class="h-4 w-4" />
					</a>
					<button
						type="button"
						onclick={() => (studio.previewPart = null)}
						class="rounded-lg p-1.5 hover:bg-white/10"
					>
						<X class="h-4 w-4" />
					</button>
				</div>
			</div>
			<div
				class="flex flex-1 items-center justify-center overflow-auto p-6"
				style="background-color: {lightboxDark ? '#0f172a' : '#f1f5f9'}; background-image: linear-gradient(45deg, rgba(128,128,128,0.18) 25%, transparent 25%), linear-gradient(-45deg, rgba(128,128,128,0.18) 25%, transparent 25%), linear-gradient(45deg, transparent 75%, rgba(128,128,128,0.18) 75%), linear-gradient(-45deg, transparent 75%, rgba(128,128,128,0.18) 75%); background-size: 20px 20px; background-position: 0 0, 0 10px, 10px -10px, -10px 0;"
			>
				<img
					src={part.src}
					alt={part.name}
					style="transform: scale({lightboxZoom / 100}); transform-origin: center;"
					class="max-h-full max-w-full object-contain transition-transform"
				/>
			</div>
		</div>
	</div>
{/if}
