<script lang="ts">
	import { studio } from '../stores/studio.svelte';

	let padEl: HTMLDivElement | null = null;
	let dragging = false;

	const dotX = $derived(((studio.controlParams.ParamAngleX + 30) / 60) * 100);
	const dotY = $derived(((30 - studio.controlParams.ParamAngleY) / 60) * 100);

	function applyFromPointer(e: PointerEvent) {
		if (!padEl) return;
		const rect = padEl.getBoundingClientRect();
		const nx = Math.max(-1, Math.min(1, ((e.clientX - rect.left) / rect.width) * 2 - 1));
		const ny = Math.max(-1, Math.min(1, -(((e.clientY - rect.top) / rect.height) * 2 - 1)));
		studio.setTrackingMode('manual');
		studio.setParam('ParamAngleX', Math.round(nx * 30 * 2) / 2);
		studio.setParam('ParamAngleY', Math.round(ny * 30 * 2) / 2);
		studio.setParam('ParamAngleZ', Math.round(-nx * 10 * 2) / 2);
		studio.setParam('ParamEyeBallX', Math.round(nx * 85) / 100);
		studio.setParam('ParamEyeBallY', Math.round(ny * 75) / 100);
		studio.setParam('ParamBodyAngleX', Math.round(nx * 8 * 2) / 2);
	}

	function setPreset(yaw: number, pitch: number, roll = 0) {
		studio.setTrackingMode('manual');
		studio.setParam('ParamAngleX', yaw);
		studio.setParam('ParamAngleY', pitch);
		studio.setParam('ParamAngleZ', roll);
		studio.setParam('ParamEyeBallX', (yaw / 30) * 0.8);
		studio.setParam('ParamEyeBallY', (pitch / 30) * 0.7);
		studio.setParam('ParamBodyAngleX', yaw * 0.25);
	}
</script>

<div class="space-y-2">
	<div class="flex items-center justify-between text-[11px]">
		<span class="font-semibold uppercase tracking-wider opacity-60">2D Head Direction Pad</span>
		<span class="font-mono opacity-65">
			X:{studio.controlParams.ParamAngleX.toFixed(0)}° Y:{studio.controlParams.ParamAngleY.toFixed(0)}°
		</span>
	</div>

	<div
		bind:this={padEl}
		role="slider"
		tabindex="0"
		aria-label="2D Head Direction Pad"
		aria-valuenow={studio.controlParams.ParamAngleX}
		onpointerdown={(e) => {
			dragging = true;
			(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
			applyFromPointer(e);
		}}
		onpointermove={(e) => {
			if (dragging) applyFromPointer(e);
		}}
		onpointerup={() => (dragging = false)}
		class="relative h-28 w-full cursor-crosshair overflow-hidden rounded-xl border border-white/10 bg-slate-900/80 select-none"
	>
		<!-- Crosshair lines -->
		<div class="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-white/10"></div>
		<div class="pointer-events-none absolute inset-y-0 left-1/2 w-px bg-white/10"></div>

		<!-- Draggable dot -->
		<div
			class="pointer-events-none absolute h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-sky-500 shadow-lg"
			style="left: {dotX}%; top: {dotY}%;"
		></div>
	</div>

	<div class="grid grid-cols-5 gap-1 text-[10px]">
		<button type="button" onclick={() => setPreset(-22, 0, 6)} class="rounded bg-white/5 py-1 hover:bg-white/10">Left</button>
		<button type="button" onclick={() => setPreset(0, 18, 0)} class="rounded bg-white/5 py-1 hover:bg-white/10">Up</button>
		<button type="button" onclick={() => setPreset(0, 0, 0)} class="rounded bg-sky-500/20 py-1 text-sky-300 hover:bg-sky-500/30">Center</button>
		<button type="button" onclick={() => setPreset(0, -18, 0)} class="rounded bg-white/5 py-1 hover:bg-white/10">Down</button>
		<button type="button" onclick={() => setPreset(22, 0, -6)} class="rounded bg-white/5 py-1 hover:bg-white/10">Right</button>
	</div>
</div>
