<script lang="ts">
	import { onMount } from 'svelte';
	import Live2DStage from '#lib/components/Live2DStage.svelte';
	import TopBar from '#lib/components/TopBar.svelte';
	import InspectorSidebar from '#lib/components/InspectorSidebar.svelte';
	import { studio } from '#lib/stores/studio.svelte.ts';
	import type { TrackingMode } from '#lib/types/live2d.ts';

	function handleKeydown(e: KeyboardEvent) {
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

		const modeParam = sp.get('mode') as TrackingMode | null;
		if (modeParam && ['cursor', 'demo', 'webcam', 'manual', 'gyro'].includes(modeParam)) {
			studio.setTrackingMode(modeParam);
		}

		const charParam = sp.get('char');
		void studio.initFromBackend().then(() => {
			if (charParam) {
				studio.selectCharacter(charParam);
			}
		});
	});
</script>

<svelte:head>
	<title>Yuki Studio — Live2D WebGL2 & FastAPI</title>
</svelte:head>

<svelte:window onkeydown={handleKeydown} />

{#if studio.isObsMode}
	<main class="h-screen w-screen overflow-hidden bg-transparent">
		<Live2DStage />
	</main>
{:else}
	<div class="flex h-screen w-screen flex-col overflow-hidden bg-slate-950 text-slate-100">
		<TopBar />
		<main class="flex min-h-0 flex-1 overflow-hidden">
			<section class="relative min-w-0 flex-1">
				<Live2DStage />
			</section>
			{#if studio.inspectorOpen}
				<InspectorSidebar />
			{/if}
		</main>
	</div>
{/if}
