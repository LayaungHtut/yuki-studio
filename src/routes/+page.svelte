<script lang="ts">
	import { onMount } from 'svelte';
	import Live2DStage from '#lib/components/Live2DStage.svelte';
	import TopBar from '#lib/components/TopBar.svelte';
	import InspectorSidebar from '#lib/components/InspectorSidebar.svelte';
	import { studio } from '#lib/stores/studio.svelte.ts';
	import { fetchGitHubPackage } from '#lib/packages/githubPackageRepo.ts';
	import { registerRemoteCharacterPacks } from '#lib/characters/registry.ts';
	import type { TrackingMode } from '#lib/types/live2d.ts';

	function handleKeydown(e: KeyboardEvent) {
		if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
			e.preventDefault();
			studio.commandPaletteOpen = !studio.commandPaletteOpen;
			return;
		}
		const target = e.target as HTMLElement | null;
		if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) {
			return;
		}
		if (e.key === 'w' || e.key === 'W') {
			studio.renderOptions = {
				...studio.renderOptions,
				showMeshWireframe: !studio.renderOptions.showMeshWireframe
			};
		} else if (e.key === 'r' || e.key === 'R') {
			studio.resetView();
		} else if (e.key === ' ') {
			e.preventDefault();
			studio.setTrackingMode(studio.trackingConfig.mode === 'demo' ? 'cursor' : 'demo');
		} else if (e.key === 'Escape' && studio.previewPart) {
			studio.previewPart = null;
		}
	}

	onMount(() => {
		const sp = new URLSearchParams(window.location.search);
		const isObs = sp.get('obs') === '1' || sp.get('obs') === 'true';
		studio.isObsMode = isObs;

		const modeParam = sp.get('mode');
		if (sp.get('card') === '1') studio.viewMode = 'holo';
		else if (sp.get('sar') === '1') studio.viewMode = 'sar';
		else if (sp.get('pet') === '1' || modeParam === 'pet') studio.viewMode = 'pet';

		if (modeParam && ['cursor', 'demo', 'webcam', 'manual', 'gyro'].includes(modeParam)) {
			studio.setTrackingMode(modeParam as TrackingMode);
		}

		const charParam = sp.get('char');
		const pkgParam = sp.get('pkg');

		void studio.initFromBackend().then(async () => {
			if (pkgParam) {
				try {
					const pkg = await fetchGitHubPackage(pkgParam);
					if (pkg.characters.length > 0) registerRemoteCharacterPacks(pkg.characters);
					studio.loadedPackages = [...studio.loadedPackages, pkg];
				} catch {
					// Ignore invalid pkg param on boot
				}
			}
			if (charParam) {
				studio.selectCharacter(charParam);
			}
		});
	});
</script>

<svelte:head>
	<title>Yuki Studio — Live2D WebGL2, 3D Cards & FastAPI</title>
</svelte:head>

<svelte:window onkeydown={handleKeydown} />

{#if studio.isObsMode || studio.viewMode === 'pet'}
	<main class="relative h-screen w-screen overflow-hidden bg-transparent">
		<Live2DStage />
		{#if studio.viewMode === 'pet' && !studio.isObsMode && (typeof window === 'undefined' || !window.petAPI)}
			<button
				type="button"
				onclick={() => (studio.viewMode = 'live2d')}
				class="absolute right-3 top-3 z-30 rounded-full border border-white/15 bg-slate-950/75 px-3 py-1 text-[11px] text-slate-200 backdrop-blur-md hover:bg-slate-800"
			>
				Exit Pet Mode
			</button>
		{/if}
	</main>
{:else}
	<div class="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
		<TopBar />
		<main class="relative flex min-h-0 flex-1 overflow-hidden">
			<!-- Keep Live2DStage mounted so Holo/SAR card modes can stream live character textures -->
			<section
				class="relative min-w-0 flex-1 {studio.viewMode === 'live2d' ? 'block' : 'pointer-events-none absolute inset-0 opacity-0'}"
			>
				<Live2DStage />
			</section>

			{#if studio.viewMode === 'holo'}
				<section class="relative z-10 min-w-0 flex-1">
					{#await import('#lib/components/HoloCardStage.svelte') then mod}
						<mod.default />
					{/await}
				</section>
			{:else if studio.viewMode === 'sar'}
				<section class="relative z-10 min-w-0 flex-1">
					{#await import('#lib/components/SarCardStage.svelte') then mod}
						<mod.default />
					{/await}
				</section>
			{/if}

			{#if studio.inspectorOpen && studio.viewMode === 'live2d'}
				<div class="fixed inset-x-0 bottom-0 z-30 h-[52vh] md:static md:h-full">
					<InspectorSidebar />
				</div>
			{/if}
		</main>
	</div>

	{#if studio.activeWidgetIds.length > 0}
		{#await import('#lib/components/PluginWidgetDock.svelte') then mod}
			<mod.default />
		{/await}
	{/if}

	{#if studio.rigCreatorOpen}
		{#await import('#lib/components/RigCreatorModal.svelte') then mod}
			<mod.default />
		{/await}
	{/if}

	{#if studio.commandPaletteOpen}
		{#await import('#lib/components/CommandPalette.svelte') then mod}
			<mod.default />
		{/await}
	{/if}
{/if}
