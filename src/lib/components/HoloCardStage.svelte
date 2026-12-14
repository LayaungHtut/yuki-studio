<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { Download, RotateCcw, Sparkles, Upload } from 'lucide-svelte';
	import { HoloCardWebGLRenderer } from '../engine/holoCardRenderer';
	import {
		buildHoloBackgroundCanvas,
		buildHoloUiFrameCanvas,
		importHoloCardFiles
	} from '../engine/holoCardAssets';
	import {
		buildStandaloneHoloCardHtml,
		captureCroppedCardLayerDataUrl
	} from '../engine/holoCardExport';
	import type { HoloCardBgPreset, HoloCardFrameStyle } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	let cardCanvasEl: HTMLCanvasElement | null = null;
	let renderer: HoloCardWebGLRenderer | null = null;
	let rafId = 0;

	let targetRotX = 0;
	let targetRotY = 0;
	let currentRotX = $state(0);
	let currentRotY = $state(0);
	let pointerInside = false;
	let autoClock = 0;

	let importedChar = $state<HTMLImageElement | HTMLCanvasElement | null>(null);
	let customBg = $state<HTMLImageElement | HTMLCanvasElement | null>(null);
	let exporting = $state(false);

	function rebuildProceduralTextures() {
		if (!renderer) return;
		const s = studio.holoSettings;
		if (s.bgPreset === 'custom' && customBg) {
			renderer.setBackgroundSource(customBg);
		} else {
			const preset = s.bgPreset === 'custom' ? 'prism_cosmos' : s.bgPreset;
			renderer.setBackgroundSource(buildHoloBackgroundCanvas(preset));
		}
		const packName = studio.currentPack.i18n.en.name;
		renderer.setUiSource(
			buildHoloUiFrameCanvas(s.frameStyle, packName, 'SSR')
		);
	}

	function tick(now: number) {
		rafId = requestAnimationFrame(tick);
		if (!renderer) return;
		autoClock = now * 0.001;

		if (!pointerInside) {
			targetRotY = Math.sin(autoClock * 0.85) * 14;
			targetRotX = Math.cos(autoClock * 0.65) * 8;
		}
		currentRotX += (targetRotX - currentRotX) * 0.12;
		currentRotY += (targetRotY - currentRotY) * 0.12;

		const s = studio.holoSettings;
		renderer.draw({
			rotXDeg: currentRotX,
			rotYDeg: currentRotY,
			depth: s.depth,
			contourGlow: s.contourGlow,
			foilPower: s.foilPower,
			volumetricMode: s.displayMode === 'slab',
			extrusionStrength: s.thickness / 24,
			transparentBg: false,
			isFrozenCanvas: s.freezeSubject,
			live2dCanvas: studio.liveCanvasEl,
			importedCharacter: importedChar,
			useLive2dSubject: s.subjectMode === 'live2d' && !importedChar
		});
	}

	function handlePointerMove(e: PointerEvent) {
		const el = e.currentTarget as HTMLElement;
		const rect = el.getBoundingClientRect();
		const nx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
		const ny = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1;
		pointerInside = true;
		targetRotY = nx * 24;
		targetRotX = -ny * 18;
	}

	async function handleImportFiles(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		if (!input.files || input.files.length === 0) return;
		try {
			const bundle = await importHoloCardFiles(Array.from(input.files));
			if (bundle.character) {
				importedChar = bundle.character;
				studio.holoSettings = { ...studio.holoSettings, subjectMode: 'imported' };
			}
			if (bundle.background) {
				customBg = bundle.background;
				studio.holoSettings = { ...studio.holoSettings, bgPreset: 'custom' };
				rebuildProceduralTextures();
			}
		} catch {
			// Ignore unsupported files
		}
		input.value = '';
	}

	function handleExportHtml() {
		exporting = true;
		try {
			const s = studio.holoSettings;
			const subjectSource =
				s.subjectMode === 'imported' && importedChar ? importedChar : studio.liveCanvasEl;
			const artDataUrl = subjectSource
				? captureCroppedCardLayerDataUrl(subjectSource, 1.4)
				: '';
			const bgCanvas =
				s.bgPreset === 'custom' && customBg
					? customBg
					: buildHoloBackgroundCanvas(s.bgPreset === 'custom' ? 'prism_cosmos' : s.bgPreset);
			const bgDataUrl =
				bgCanvas instanceof HTMLCanvasElement
					? bgCanvas.toDataURL('image/png')
					: captureCroppedCardLayerDataUrl(bgCanvas, 1.4);
			const uiCanvas = buildHoloUiFrameCanvas(
				s.frameStyle,
				studio.currentPack.i18n.en.name,
				'SSR'
			);
			const html = buildStandaloneHoloCardHtml({
				name: studio.currentPack.i18n.en.name,
				aspect: 1.4,
				displayMode: s.displayMode,
				depth: s.depth,
				thickness: s.thickness,
				contourGlow: s.contourGlow,
				foilPower: s.foilPower,
				characterDataUrl: artDataUrl,
				backgroundDataUrl: bgDataUrl,
				uiDataUrl: uiCanvas.toDataURL('image/png')
			});
			const blob = new Blob([html], { type: 'text/html;charset=utf-8' });
			const url = URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = url;
			a.download = `${studio.characterId}-holo-card.html`;
			a.click();
			URL.revokeObjectURL(url);
		} finally {
			exporting = false;
		}
	}

	$effect(() => {
		const _bg = studio.holoSettings.bgPreset;
		const _frame = studio.holoSettings.frameStyle;
		const _char = studio.characterId;
		void _bg;
		void _frame;
		void _char;
		rebuildProceduralTextures();
	});

	onMount(() => {
		if (!cardCanvasEl) return;
		renderer = new HoloCardWebGLRenderer(cardCanvasEl);
		rebuildProceduralTextures();
		rafId = requestAnimationFrame(tick);
	});

	onDestroy(() => {
		cancelAnimationFrame(rafId);
		renderer?.dispose();
		renderer = null;
	});
</script>

<div class="flex h-full w-full flex-col lg:flex-row bg-gradient-to-br from-slate-950 via-indigo-950/60 to-slate-950 text-slate-100">
	<!-- Interactive 3D Holo Card Viewport -->
	<div
		class="relative flex flex-1 items-center justify-center overflow-hidden p-6"
		role="region"
		aria-label="Holo Card 3D Stage"
		onpointermove={handlePointerMove}
		onpointerleave={() => (pointerInside = false)}
	>
		<canvas
			bind:this={cardCanvasEl}
			width="720"
			height="1008"
			class="max-h-[82vh] max-w-full rounded-2xl shadow-2xl"
			style="aspect-ratio: 5 / 7; transform: perspective(1100px) rotateX({currentRotX * 0.45}deg) rotateY({currentRotY * 0.45}deg);"
		></canvas>
		<div class="pointer-events-none absolute bottom-4 left-4 rounded-full border border-white/10 bg-slate-950/70 px-3 py-1 text-[11px] text-slate-300 backdrop-blur-md">
			Move cursor across card to tilt · {studio.holoSettings.displayMode === 'slab' ? '3D Crystal Slab' : '2.5D Flat Foil'}
		</div>
	</div>

	<!-- Holo Card Controls -->
	<div class="w-full shrink-0 overflow-y-auto border-t border-white/10 bg-slate-950/85 p-4 backdrop-blur-xl lg:w-80 lg:border-l lg:border-t-0 space-y-4 text-xs">
		<div class="flex items-center justify-between">
			<h2 class="flex items-center gap-1.5 text-sm font-semibold">
				<Sparkles class="h-4 w-4 text-sky-400" /> Holo Card Studio
			</h2>
			<button
				type="button"
				onclick={() => (importedChar = null)}
				class="flex items-center gap-1 text-[11px] text-sky-400 hover:underline"
			>
				<RotateCcw class="h-3 w-3" /> Live Rig
			</button>
		</div>

		<div class="grid grid-cols-2 gap-1.5">
			<button
				type="button"
				onclick={() => (studio.holoSettings = { ...studio.holoSettings, displayMode: 'slab' })}
				class="rounded-xl border py-2 font-medium {studio.holoSettings.displayMode === 'slab'
					? 'border-sky-400 bg-sky-500/20 text-sky-300'
					: 'border-white/10 bg-slate-900/60'}"
			>
				3D Slab
			</button>
			<button
				type="button"
				onclick={() => (studio.holoSettings = { ...studio.holoSettings, displayMode: 'flat' })}
				class="rounded-xl border py-2 font-medium {studio.holoSettings.displayMode === 'flat'
					? 'border-sky-400 bg-sky-500/20 text-sky-300'
					: 'border-white/10 bg-slate-900/60'}"
			>
				Flat Card
			</button>
		</div>

		<div class="space-y-2.5">
			<div>
				<div class="mb-1 flex justify-between"><span>Parallax Depth</span><span class="font-mono">{studio.holoSettings.depth.toFixed(2)}</span></div>
				<input type="range" min="-2.5" max="2.5" step="0.05" bind:value={studio.holoSettings.depth} class="w-full accent-sky-500" />
			</div>
			<div>
				<div class="mb-1 flex justify-between"><span>Slab Thickness</span><span class="font-mono">{studio.holoSettings.thickness}mm</span></div>
				<input type="range" min="8" max="48" step="1" bind:value={studio.holoSettings.thickness} class="w-full accent-sky-500" />
			</div>
			<div>
				<div class="mb-1 flex justify-between"><span>Contour Glow</span><span class="font-mono">{studio.holoSettings.contourGlow.toFixed(2)}</span></div>
				<input type="range" min="0" max="2.5" step="0.05" bind:value={studio.holoSettings.contourGlow} class="w-full accent-sky-500" />
			</div>
			<div>
				<div class="mb-1 flex justify-between"><span>Foil Power</span><span class="font-mono">{studio.holoSettings.foilPower.toFixed(2)}</span></div>
				<input type="range" min="0" max="1.5" step="0.05" bind:value={studio.holoSettings.foilPower} class="w-full accent-sky-500" />
			</div>
		</div>

		<div>
			<div class="mb-1.5 text-[11px] font-semibold uppercase tracking-wider opacity-60">Background Preset</div>
			<div class="grid grid-cols-2 gap-1.5">
				{#each ['crystal_clear', 'prism_cosmos', 'sakura_shrine', 'cyber_holo'] as preset (preset)}
					<button
						type="button"
						onclick={() => (studio.holoSettings = { ...studio.holoSettings, bgPreset: preset as HoloCardBgPreset })}
						class="rounded-lg border px-2 py-1.5 capitalize {studio.holoSettings.bgPreset === preset
							? 'border-sky-400 bg-sky-500/20 text-sky-300'
							: 'border-white/10 bg-slate-900/60'}"
					>
						{preset.replace('_', ' ')}
					</button>
				{/each}
			</div>
		</div>

		<div>
			<div class="mb-1.5 text-[11px] font-semibold uppercase tracking-wider opacity-60">Frame Style</div>
			<div class="grid grid-cols-4 gap-1">
				{#each ['ssr', 'cyber', 'minimal', 'none'] as frame (frame)}
					<button
						type="button"
						onclick={() => (studio.holoSettings = { ...studio.holoSettings, frameStyle: frame as HoloCardFrameStyle })}
						class="rounded-lg border py-1.5 uppercase {studio.holoSettings.frameStyle === frame
							? 'border-sky-400 bg-sky-500/20 text-sky-300'
							: 'border-white/10 bg-slate-900/60'}"
					>
						{frame}
					</button>
				{/each}
			</div>
		</div>

		<label class="flex cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 py-2 hover:bg-white/5">
			<Upload class="h-3.5 w-3.5 text-sky-400" />
			<span>Import Custom Art PNG</span>
			<input type="file" accept="image/*" multiple class="hidden" onchange={handleImportFiles} />
		</label>

		<button
			type="button"
			disabled={exporting}
			onclick={handleExportHtml}
			class="flex w-full items-center justify-center gap-1.5 rounded-xl bg-sky-500 py-2.5 font-semibold text-white hover:bg-sky-400 disabled:opacity-50"
		>
			<Download class="h-4 w-4" />
			<span>{exporting ? 'Exporting...' : 'Export Offline HTML Card'}</span>
		</button>
	</div>
</div>
