<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { Live2DWebGLRenderer } from '../engine/webglRenderer';
	import { Live2DPhysicsEngine } from '../engine/physics';
	import { findCharacterPack } from '../characters/registry';
	import { parseRigManifest } from '../characters/parseRig';
	import { applyActorView, mirrorParams, type GuestActor } from '../stage/cast';
	import { createDefaultParams, type ParamValues, type RenderOptions } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	interface Props {
		guest: GuestActor;
	}

	let { guest }: Props = $props();

	let canvasEl: HTMLCanvasElement | null = null;
	let renderer: Live2DWebGLRenderer | null = null;
	const physics = new Live2DPhysicsEngine();
	let abort: AbortController | null = null;
	let rafId = 0;
	let lastTime = 0;
	let idleClock = Math.random() * 10;

	async function loadGuestRig() {
		if (!renderer) return;
		const pack = findCharacterPack(guest.characterId);
		if (!pack) return;
		abort?.abort();
		const controller = new AbortController();
		abort = controller;
		try {
			const res = await fetch(pack.rigUrl, { signal: controller.signal });
			if (!res.ok) return;
			const raw = await res.json();
			if (controller.signal.aborted) return;
			const manifest = parseRigManifest(raw, pack.id, { assetBaseUrl: pack.assetBase });
			await renderer.loadRig(manifest, pack.render, controller.signal);
			physics.reset();
		} catch {
			// Ignore cancelled loads
		}
	}

	const mirrorScratch: ParamValues = createDefaultParams();
	const viewScratch: RenderOptions = { ...studio.renderOptions };

	function tick(now: number) {
		rafId = requestAnimationFrame(tick);
		if (!renderer) return;
		const dt = lastTime > 0 ? Math.min((now - lastTime) / 1000, 0.05) : 0.016;
		lastTime = now;
		idleClock += dt;

		let input: ParamValues;
		if (guest.linked) {
			input = guest.mirror ? mirrorParams(studio.liveParams, mirrorScratch) : { ...studio.liveParams };
		} else {
			input = createDefaultParams();
			input.ParamAngleX = Math.sin(idleClock * 0.9) * 10;
			input.ParamAngleY = Math.sin(idleClock * 0.6 + 1.1) * 6;
			input.ParamAngleZ = Math.cos(idleClock * 0.7) * 4;
			input.ParamEyeBallX = Math.sin(idleClock * 0.9 + 0.4) * 0.4;
		}

		const out = physics.update(dt, input, studio.physicsConfig, !guest.linked);
		const view = applyActorView(studio.renderOptions, guest, viewScratch);
		view.backgroundStyle = 'transparent';
		renderer.render(out, view);
	}

	$effect(() => {
		const _cid = guest.characterId;
		if (renderer && _cid) {
			void loadGuestRig();
		}
	});

	onMount(() => {
		if (!canvasEl) return;
		renderer = new Live2DWebGLRenderer(canvasEl, {
			onContextRestored: () => void loadGuestRig()
		});
		void loadGuestRig();
		rafId = requestAnimationFrame(tick);
	});

	onDestroy(() => {
		cancelAnimationFrame(rafId);
		abort?.abort();
		renderer?.dispose();
		renderer = null;
	});
</script>

<canvas
	bind:this={canvasEl}
	class="pointer-events-none absolute inset-0 h-full w-full"
	aria-label="Guest actor {guest.characterId}"
></canvas>
