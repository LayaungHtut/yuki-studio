<script lang="ts">
	import {
		Camera,
		Grid3x3,
		Mic,
		MicOff,
		Moon,
		MousePointer2,
		Music,
		PanelRightClose,
		PanelRightOpen,
		Play,
		PlusCircle,
		RotateCcw,
		Search,
		SlidersHorizontal,
		Smartphone,
		Sun,
		Sparkles
	} from 'lucide-svelte';
	import { LOCALES, t } from '../i18n/translations';
	import { studio, type StudioViewMode } from '../stores/studio.svelte';
	import type { TrackingMode } from '../types/live2d';

	let bgmAudio: HTMLAudioElement | null = null;
	let bgmPlaying = $state(false);

	function toggleBgm() {
		if (!bgmAudio) {
			bgmAudio = new Audio('/bgm/default.m4a');
			bgmAudio.loop = true;
			bgmAudio.volume = 0.35;
		}
		if (bgmPlaying) {
			bgmAudio.pause();
			bgmPlaying = false;
		} else {
			void bgmAudio.play().then(() => (bgmPlaying = true)).catch(() => {});
		}
	}

	let pickerOpen = $state(false);
	let search = $state('');

	const filteredPacks = $derived.by(() => {
		const q = search.trim().toLowerCase();
		if (!q) return studio.packs;
		return studio.packs.filter((p) => {
			const en = p.i18n.en;
			const zh = p.i18n['zh-CN'];
			return (
				p.id.toLowerCase().includes(q) ||
				en.name.toLowerCase().includes(q) ||
				zh.name.toLowerCase().includes(q) ||
				en.keywords.toLowerCase().includes(q)
			);
		});
	});

	function selectMode(mode: TrackingMode, source?: 'webcam' | 'iphone') {
		if (source) studio.trackingSource = source;
		studio.setTrackingMode(mode);
	}
</script>

<header
	class="z-20 flex h-13 shrink-0 items-center justify-between gap-2 border-b px-3 backdrop-blur-xl transition-colors {studio.darkMode
		? 'border-white/10 bg-slate-950/80 text-slate-100'
		: 'border-slate-200 bg-white/85 text-slate-900'}"
>
	<!-- Left: Brand + Character Switcher -->
	<div class="flex items-center gap-2.5">
		<div class="flex items-center gap-2 font-semibold tracking-tight">
			<span
				class="flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500 to-indigo-600 text-white shadow-sm"
			>
				<Sparkles class="h-4 w-4" />
			</span>
			<span class="hidden text-sm sm:inline">Yuki Studio</span>
		</div>

		<div class="relative">
			<button
				type="button"
				onclick={() => (pickerOpen = !pickerOpen)}
				class="flex items-center gap-2 rounded-xl border px-2.5 py-1.5 text-xs font-medium transition {studio.darkMode
					? 'border-white/10 bg-slate-900/90 hover:bg-slate-800'
					: 'border-slate-200 bg-slate-100 hover:bg-slate-200/80'}"
			>
				<span
					class="h-2.5 w-2.5 rounded-full"
					style="background-color: {studio.currentPack.accent}"
				></span>
				<span>{studio.currentPack.i18n.en.name}</span>
				<span class="text-[10px] opacity-60">({studio.packs.length})</span>
			</button>

			{#if pickerOpen}
				<!-- svelte-ignore a11y_click_events_have_key_events -->
				<!-- svelte-ignore a11y_no_static_element_interactions -->
				<div class="fixed inset-0 z-30" onclick={() => (pickerOpen = false)}></div>
				<div
					class="absolute left-0 top-full z-40 mt-2 w-72 overflow-hidden rounded-2xl border shadow-2xl backdrop-blur-xl {studio.darkMode
						? 'border-white/15 bg-slate-900/95 text-slate-100'
						: 'border-slate-200 bg-white/95 text-slate-900'}"
				>
					<div class="border-b p-2 {studio.darkMode ? 'border-white/10' : 'border-slate-200'}">
						<input
							type="text"
							bind:value={search}
							placeholder="Search {studio.packs.length} characters..."
							class="w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none {studio.darkMode
								? 'border-white/10 bg-slate-950 text-slate-100 placeholder:text-slate-500'
								: 'border-slate-200 bg-slate-50 text-slate-900'}"
						/>
					</div>
					<div class="max-h-72 overflow-y-auto p-1.5">
						{#each filteredPacks as pack (pack.id)}
							<button
								type="button"
								onclick={() => {
									studio.selectCharacter(pack.id);
									pickerOpen = false;
								}}
								class="flex w-full items-center justify-between rounded-xl px-2.5 py-2 text-left text-xs transition {pack.id ===
								studio.characterId
									? 'bg-sky-500/20 text-sky-400 font-semibold'
									: studio.darkMode
										? 'hover:bg-white/5'
										: 'hover:bg-slate-100'}"
							>
								<div class="flex items-center gap-2 truncate">
									<span
										class="h-2.5 w-2.5 shrink-0 rounded-full"
										style="background-color: {pack.accent}"
									></span>
									<span class="truncate">{pack.i18n.en.name}</span>
								</div>
								<span class="text-[10px] opacity-50">{pack.id}</span>
							</button>
						{/each}
					</div>
				</div>
			{/if}
		</div>

		<!-- View Mode Switcher (desktop pills + mobile select) -->
		<div
			class="hidden items-center gap-0.5 rounded-xl border p-0.5 md:flex {studio.darkMode
				? 'border-white/10 bg-slate-900/80'
				: 'border-slate-200 bg-slate-100'}"
		>
			{#each [
				{ id: 'live2d', label: t(studio.locale, 'studio') },
				{ id: 'holo', label: t(studio.locale, 'holo') },
				{ id: 'sar', label: t(studio.locale, 'sar') },
				{ id: 'pet', label: t(studio.locale, 'pet') }
			] as vm (vm.id)}
				<button
					type="button"
					onclick={() => (studio.viewMode = vm.id as StudioViewMode)}
					class="rounded-lg px-2 py-1 text-[11px] font-medium transition {studio.viewMode === vm.id
						? 'bg-indigo-500 text-white shadow-sm'
						: 'opacity-70 hover:opacity-100'}"
				>
					{vm.label}
				</button>
			{/each}
		</div>

		<select
			aria-label="Studio Mode"
			bind:value={studio.viewMode}
			class="rounded-lg border px-1.5 py-1 text-[11px] outline-none md:hidden {studio.darkMode
				? 'border-white/10 bg-slate-900 text-slate-200'
				: 'border-slate-200 bg-slate-100 text-slate-800'}"
		>
			<option value="live2d">{t(studio.locale, 'studio')}</option>
			<option value="holo">{t(studio.locale, 'holo')}</option>
			<option value="sar">{t(studio.locale, 'sar')}</option>
			<option value="pet">{t(studio.locale, 'pet')}</option>
		</select>
	</div>

	<!-- Center: Tracking Mode Pills -->
	<div
		class="hidden items-center gap-1 rounded-xl border p-1 md:flex {studio.darkMode
			? 'border-white/10 bg-slate-900/80'
			: 'border-slate-200 bg-slate-100'}"
	>
		<button
			type="button"
			onclick={() => selectMode('cursor')}
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition {studio
				.trackingConfig.mode === 'cursor'
				? 'bg-sky-500 text-white shadow-sm'
				: 'opacity-70 hover:opacity-100'}"
		>
			<MousePointer2 class="h-3.5 w-3.5" />
			<span>Cursor</span>
		</button>
		<button
			type="button"
			onclick={() => selectMode('demo')}
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition {studio
				.trackingConfig.mode === 'demo'
				? 'bg-sky-500 text-white shadow-sm'
				: 'opacity-70 hover:opacity-100'}"
		>
			<Play class="h-3.5 w-3.5" />
			<span>Demo</span>
		</button>
		<button
			type="button"
			onclick={() => selectMode('webcam', 'webcam')}
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition {studio
				.trackingConfig.mode === 'webcam' && studio.trackingSource === 'webcam'
				? 'bg-emerald-500 text-white shadow-sm'
				: 'opacity-70 hover:opacity-100'}"
		>
			<Camera class="h-3.5 w-3.5" />
			<span>Webcam</span>
		</button>
		<button
			type="button"
			onclick={() => selectMode('webcam', 'iphone')}
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition {studio
				.trackingConfig.mode === 'webcam' && studio.trackingSource === 'iphone'
				? 'bg-violet-500 text-white shadow-sm'
				: 'opacity-70 hover:opacity-100'}"
		>
			<Smartphone class="h-3.5 w-3.5" />
			<span>iPhone</span>
		</button>
		<button
			type="button"
			onclick={() => selectMode('manual')}
			class="flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium transition {studio
				.trackingConfig.mode === 'manual'
				? 'bg-amber-500 text-white shadow-sm'
				: 'opacity-70 hover:opacity-100'}"
		>
			<SlidersHorizontal class="h-3.5 w-3.5" />
			<span>Manual</span>
		</button>
	</div>

	<!-- Right: Quick Tools + Backend Status -->
	<div class="flex items-center gap-1">
		<button
			type="button"
			title={t(studio.locale, 'creator')}
			onclick={() => (studio.rigCreatorOpen = true)}
			class="hidden items-center gap-1 rounded-lg border border-sky-500/30 bg-sky-500/10 px-2 py-1 text-[11px] font-medium text-sky-300 hover:bg-sky-500/20 lg:flex"
		>
			<PlusCircle class="h-3.5 w-3.5" />
			<span>{t(studio.locale, 'creator')}</span>
		</button>

		<button
			type="button"
			title="Toggle Studio BGM"
			onclick={toggleBgm}
			class="rounded-lg p-1.5 transition {bgmPlaying
				? 'bg-emerald-500/20 text-emerald-400'
				: 'opacity-70 hover:bg-white/10 hover:opacity-100'}"
		>
			<Music class="h-4 w-4" />
		</button>

		<select
			aria-label="Language"
			bind:value={studio.locale}
			class="rounded-lg border px-1.5 py-1 text-[11px] outline-none {studio.darkMode
				? 'border-white/10 bg-slate-900 text-slate-200'
				: 'border-slate-200 bg-slate-100 text-slate-800'}"
		>
			{#each LOCALES as loc (loc.id)}
				<option value={loc.id}>{loc.short}</option>
			{/each}
		</select>

		<button
			type="button"
			title="Command Palette (Ctrl+K)"
			onclick={() => (studio.commandPaletteOpen = true)}
			class="hidden items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px] opacity-75 transition hover:opacity-100 sm:flex {studio.darkMode
				? 'border-white/10 bg-slate-900/80'
				: 'border-slate-200 bg-slate-100'}"
		>
			<Search class="h-3 w-3" />
			<span>⌘K</span>
		</button>
		<span
			title={studio.backendOnline ? 'FastAPI Backend Connected' : 'FastAPI Backend Offline'}
			class="hidden items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] lg:flex {studio.backendOnline
				? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
				: 'border-amber-500/30 bg-amber-500/10 text-amber-400'}"
		>
			<span
				class="h-1.5 w-1.5 rounded-full {studio.backendOnline ? 'bg-emerald-400' : 'bg-amber-400'}"
			></span>
			<span>{studio.backendOnline ? 'FastAPI' : 'Static'}</span>
		</span>

		<button
			type="button"
			title="Toggle Microphone Lip-Sync"
			onclick={() =>
				(studio.trackingConfig = {
					...studio.trackingConfig,
					audioLipSync: !studio.trackingConfig.audioLipSync
				})}
			class="rounded-lg p-1.5 transition {studio.trackingConfig.audioLipSync
				? 'bg-rose-500/20 text-rose-400'
				: 'opacity-70 hover:bg-white/10 hover:opacity-100'}"
		>
			{#if studio.trackingConfig.audioLipSync}
				<Mic class="h-4 w-4" />
			{:else}
				<MicOff class="h-4 w-4" />
			{/if}
		</button>

		<button
			type="button"
			title="Toggle Mesh Wireframe (W)"
			onclick={() =>
				(studio.renderOptions = {
					...studio.renderOptions,
					showMeshWireframe: !studio.renderOptions.showMeshWireframe
				})}
			class="rounded-lg p-1.5 transition {studio.renderOptions.showMeshWireframe
				? 'bg-sky-500/20 text-sky-400'
				: 'opacity-70 hover:bg-white/10 hover:opacity-100'}"
		>
			<Grid3x3 class="h-4 w-4" />
		</button>

		<button
			type="button"
			title="Reset View (R)"
			onclick={() => studio.resetView()}
			class="rounded-lg p-1.5 opacity-70 transition hover:bg-white/10 hover:opacity-100"
		>
			<RotateCcw class="h-4 w-4" />
		</button>

		<button
			type="button"
			title="Capture PNG Snapshot"
			onclick={() => (studio.snapshotTick += 1)}
			class="rounded-lg p-1.5 opacity-70 transition hover:bg-white/10 hover:opacity-100"
		>
			<Camera class="h-4 w-4" />
		</button>

		<button
			type="button"
			title="Toggle Light / Dark Theme"
			onclick={() => (studio.darkMode = !studio.darkMode)}
			class="rounded-lg p-1.5 opacity-70 transition hover:bg-white/10 hover:opacity-100"
		>
			{#if studio.darkMode}
				<Sun class="h-4 w-4" />
			{:else}
				<Moon class="h-4 w-4" />
			{/if}
		</button>

		<button
			type="button"
			title="Toggle Inspector Panel"
			onclick={() => (studio.inspectorOpen = !studio.inspectorOpen)}
			class="rounded-lg p-1.5 opacity-70 transition hover:bg-white/10 hover:opacity-100"
		>
			{#if studio.inspectorOpen}
				<PanelRightClose class="h-4 w-4" />
			{:else}
				<PanelRightOpen class="h-4 w-4" />
			{/if}
		</button>
	</div>
</header>
