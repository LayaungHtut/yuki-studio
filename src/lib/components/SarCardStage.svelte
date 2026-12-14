<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { Download, Layers, Save, Trash2, Upload, Video } from 'lucide-svelte';
	import { createSarRenderer, type SarLook, type SarRenderer } from '../sarCard/sarRenderer';
	import {
		DEFAULT_FACE,
		DEFAULT_SETTINGS,
		cleanEffect,
		itemFromFile,
		itemToFile,
		type SarEffect,
		type SarItem
	} from '../sarCard/sarPresets';
	import { studio } from '../stores/studio.svelte';

	let canvasEl: HTMLCanvasElement | null = null;
	let renderer: SarRenderer | null = null;
	let rafId = 0;

	let sarEffect = $state<SarEffect>(cleanEffect({ pattern: 0, material: 0, lighting: 3, motif: 1, holo: 100, glass: 100, sand: 100, depth: 100 }));
	let title = $state(DEFAULT_FACE.title);
	let rarity = $state(DEFAULT_FACE.rarity);
	let autoAngle = $state(14);
	let pointerYaw = 0;
	let pointerPitch = 0;
	let pointerInside = false;

	const LIBRARY_KEY = 'yuki-sar-library-v1';
	let savedCards = $state<SarItem[]>([]);
	let recording = $state(false);
	let recorder: MediaRecorder | null = null;

	function loadLibrary() {
		try {
			const raw = localStorage.getItem(LIBRARY_KEY);
			if (raw) savedCards = JSON.parse(raw) as SarItem[];
		} catch {
			savedCards = [];
		}
	}

	function saveToLibrary() {
		const item: SarItem = {
			id: `sar-${Date.now()}`,
			kind: 'card',
			name: title.trim() || studio.currentPack.i18n.en.name,
			createdAt: Date.now(),
			face: { title, rarity, fit: { scale: 1, x: 0, y: 0 } },
			effect: { ...sarEffect },
			settings: { ...DEFAULT_SETTINGS, angle: autoAngle }
		};
		savedCards = [item, ...savedCards].slice(0, 20);
		try {
			localStorage.setItem(LIBRARY_KEY, JSON.stringify(savedCards));
		} catch {
			// Ignore quota errors
		}
	}

	function deleteFromLibrary(id: string) {
		savedCards = savedCards.filter((c) => c.id !== id);
		try {
			localStorage.setItem(LIBRARY_KEY, JSON.stringify(savedCards));
		} catch {
			// Ignore
		}
	}

	function applySavedCard(item: SarItem) {
		if (item.effect) sarEffect = { ...item.effect };
		if (item.face) {
			title = item.face.title;
			rarity = item.face.rarity;
			renderer?.upload('u_fg', buildFrameCanvas());
		}
		if (item.settings) autoAngle = item.settings.angle;
	}

	function toggleRecordWebm() {
		if (recording && recorder) {
			recorder.stop();
			return;
		}
		if (!canvasEl || typeof MediaRecorder === 'undefined') return;
		const stream = canvasEl.captureStream(30);
		const chunks: Blob[] = [];
		const mr = new MediaRecorder(stream, { mimeType: 'video/webm' });
		recorder = mr;
		recording = true;
		mr.ondataavailable = (e) => {
			if (e.data.size > 0) chunks.push(e.data);
		};
		mr.onstop = () => {
			recording = false;
			recorder = null;
			const blob = new Blob(chunks, { type: 'video/webm' });
			const url = URL.createObjectURL(blob);
			const a = document.createElement('a');
			a.href = url;
			a.download = `${studio.characterId}-sar-turntable.webm`;
			a.click();
			URL.revokeObjectURL(url);
		};
		mr.start();
		setTimeout(() => {
			if (mr.state === 'recording') mr.stop();
		}, 5000);
	}

	const PATTERNS = ['Starburst', 'Prism Grid', 'Cosmos Waves', 'Cracked Ice', 'Diagonal Foil', 'Diamond'];
	const MATERIALS = ['SAR Quicksand', 'Acrylic Brick', 'Cracked Ice', 'Etched Foil', 'Matte Spot UV', 'Clean TCG'];
	const LIGHTINGS = ['Gallery', 'Dramatic Rim', 'Golden Hour', 'Moonlit Prism'];

	const DEFAULT_LOOK: SarLook = {
		cardWidth: 1.0,
		aspect: 1.4,
		charRect: [0.06, 0.08, 0.88, 0.84],
		glints: [
			[0.2, 0.25, 0.08, 0.08],
			[0.78, 0.22, 0.07, 0.07],
			[0.5, 0.72, 0.09, 0.09]
		],
		motif: 1,
		lighting: 3,
		edgeBase: [0.2, 0.3, 0.58],
		edgeSpec: [0.78, 0.96, 1.0],
		metalTint: [0.72, 0.92, 1.0],
		aura: [0.42, 0.78, 1.0],
		sand1: [0.55, 0.95, 1.0],
		sand2: [0.85, 0.65, 1.0],
		studio: [0.06, 0.08, 0.15],
		astro: [0.5, 0.4],
		part1: [0.6, 0.85, 1.0],
		part2: [1.0, 0.72, 0.92],
		sequins: [
			[0.6, 0.9, 1.0],
			[1.0, 0.75, 0.9],
			[0.7, 0.8, 1.0],
			[1.0, 0.95, 0.7]
		]
	};

	function makeBlankCanvas(w = 512, h = 716, fill?: string): HTMLCanvasElement {
		const c = document.createElement('canvas');
		c.width = w;
		c.height = h;
		const ctx = c.getContext('2d')!;
		if (fill) {
			ctx.fillStyle = fill;
			ctx.fillRect(0, 0, w, h);
		}
		return c;
	}

	function buildFrameCanvas(): HTMLCanvasElement {
		const c = makeBlankCanvas(640, 896);
		const ctx = c.getContext('2d')!;
		const grad = ctx.createLinearGradient(0, 0, 640, 896);
		grad.addColorStop(0, '#7dd3fc');
		grad.addColorStop(0.5, '#c084fc');
		grad.addColorStop(1, '#38bdf8');
		ctx.strokeStyle = grad;
		ctx.lineWidth = 22;
		ctx.strokeRect(20, 20, 600, 856);

		// Name plate
		ctx.fillStyle = 'rgba(10, 18, 42, 0.78)';
		ctx.fillRect(46, 770, 548, 82);
		ctx.strokeStyle = grad;
		ctx.lineWidth = 3;
		ctx.strokeRect(46, 770, 548, 82);

		ctx.fillStyle = '#f8fafc';
		ctx.font = 'bold 34px system-ui, sans-serif';
		ctx.fillText(title || studio.currentPack.i18n.en.name, 68, 824);

		ctx.fillStyle = '#38bdf8';
		ctx.font = 'bold 26px system-ui, sans-serif';
		ctx.textAlign = 'right';
		ctx.fillText(rarity || 'SSR', 572, 822);
		return c;
	}

	function loadImg(url: string): Promise<HTMLImageElement | null> {
		return new Promise((resolve) => {
			const img = new Image();
			img.crossOrigin = 'anonymous';
			img.onload = () => resolve(img);
			img.onerror = () => resolve(null);
			img.src = url;
		});
	}

	async function initTextures() {
		if (!renderer) return;
		const city = await loadImg('/sar-card/city.png');
		const pose = await loadImg('/sar-card/pose.png');

		const bg = city ?? makeBlankCanvas(640, 896, '#0f172a');
		renderer.upload('u_bg', bg);

		if (pose) {
			renderer.upload('u_mid', pose);
		} else if (studio.liveCanvasEl) {
			renderer.upload('u_mid', studio.liveCanvasEl);
		} else {
			renderer.upload('u_mid', makeBlankCanvas(640, 896));
		}

		renderer.upload('u_fg', buildFrameCanvas());
		renderer.upload('u_map', makeBlankCanvas(256, 358, '#808080'));
		renderer.upload('u_spec', makeBlankCanvas(256, 358, '#ffffff'));
	}

	function tick(now: number) {
		rafId = requestAnimationFrame(tick);
		if (!renderer) return;
		const t = now * 0.001;
		const rad = (autoAngle * Math.PI) / 180;
		const yaw = pointerInside ? pointerYaw : Math.sin(t * 0.9) * rad;
		const pitch = pointerInside ? pointerPitch : Math.cos(t * 0.65) * (rad * 0.65);

		if (studio.liveCanvasEl) {
			renderer.upload('u_mid', studio.liveCanvasEl);
		}

		renderer.draw({
			time: t,
			yaw,
			pitch,
			pull: 0,
			pullX: 0,
			pullY: 0,
			scale: 1,
			pattern: sarEffect.pattern,
			material: sarEffect.material,
			bgMode: 0,
			holo: sarEffect.holo / 100,
			glass: sarEffect.glass / 100,
			sand: sarEffect.sand / 100,
			glint: 1.0,
			depth: sarEffect.depth / 100,
			face: [0.5, 0.35, 0.25, 0.25],
			arm: [0, 0],
			lighting: sarEffect.lighting,
			motif: sarEffect.motif
		});
	}

	function handleExportSarJson() {
		const item: SarItem = {
			id: `sar-${Date.now()}`,
			kind: 'card',
			name: title || studio.currentPack.i18n.en.name,
			createdAt: Date.now(),
			face: { title, rarity, fit: { scale: 1, x: 0, y: 0 } },
			effect: sarEffect,
			settings: { ...DEFAULT_SETTINGS, angle: autoAngle }
		};
		const json = itemToFile(item);
		const blob = new Blob([json], { type: 'application/json' });
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = `${studio.characterId}.sarcard.json`;
		a.click();
		URL.revokeObjectURL(url);
	}

	async function handleImportSarJson(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		try {
			const parsed = itemFromFile(JSON.parse(await file.text()));
			if (parsed.effect) sarEffect = parsed.effect;
			if (parsed.face) {
				title = parsed.face.title;
				rarity = parsed.face.rarity;
				renderer?.upload('u_fg', buildFrameCanvas());
			}
			if (parsed.settings) autoAngle = parsed.settings.angle;
		} catch {
			// Ignore malformed sarcard json
		}
		input.value = '';
	}

	function handleSnapshotPng() {
		if (!canvasEl) return;
		const a = document.createElement('a');
		a.href = canvasEl.toDataURL('image/png');
		a.download = `${studio.characterId}-sar-card.png`;
		a.click();
	}

	$effect(() => {
		const _t = title;
		const _r = rarity;
		void _t;
		void _r;
		if (renderer) renderer.upload('u_fg', buildFrameCanvas());
	});

	onMount(() => {
		loadLibrary();
		if (!canvasEl) return;
		renderer = createSarRenderer(canvasEl, DEFAULT_LOOK);
		void initTextures();
		rafId = requestAnimationFrame(tick);
	});

	onDestroy(() => {
		cancelAnimationFrame(rafId);
		renderer?.dispose();
		renderer = null;
	});
</script>

<div class="flex h-full w-full flex-col lg:flex-row bg-slate-950 text-slate-100">
	<div
		class="relative flex flex-1 items-center justify-center overflow-hidden p-4"
		role="region"
		aria-label="SAR 3D Foil Card Stage"
		onpointermove={(e) => {
			const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
			const nx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 2 - 1;
			const ny = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 2 - 1;
			pointerInside = true;
			pointerYaw = nx * 0.42;
			pointerPitch = -ny * 0.32;
		}}
		onpointerleave={() => (pointerInside = false)}
	>
		<canvas
			bind:this={canvasEl}
			width="720"
			height="1008"
			class="max-h-[84vh] max-w-full rounded-2xl shadow-2xl"
			style="aspect-ratio: 5 / 7;"
		></canvas>
	</div>

	<div class="w-full shrink-0 overflow-y-auto border-t border-white/10 bg-slate-950/90 p-4 lg:w-80 lg:border-l lg:border-t-0 space-y-4 text-xs">
		<h2 class="flex items-center gap-1.5 text-sm font-semibold">
			<Layers class="h-4 w-4 text-violet-400" /> SAR 3D Foil Studio
		</h2>

		<div class="grid grid-cols-3 gap-1.5">
			<input type="text" bind:value={title} placeholder="Card Title" class="col-span-2 rounded-lg border border-white/10 bg-slate-900 px-2.5 py-1.5" />
			<input type="text" bind:value={rarity} placeholder="SSR" class="rounded-lg border border-white/10 bg-slate-900 px-2 py-1.5 text-center font-bold" />
		</div>

		<div>
			<div class="mb-1 text-[11px] font-semibold uppercase opacity-60">Holo Pattern</div>
			<div class="grid grid-cols-2 gap-1">
				{#each PATTERNS as label, idx (label)}
					<button
						type="button"
						onclick={() => (sarEffect = { ...sarEffect, pattern: idx })}
						class="rounded-lg border px-2 py-1 text-left {sarEffect.pattern === idx
							? 'border-violet-400 bg-violet-500/20 text-violet-300'
							: 'border-white/10 bg-slate-900/60'}"
					>
						{label}
					</button>
				{/each}
			</div>
		</div>

		<div>
			<div class="mb-1 text-[11px] font-semibold uppercase opacity-60">Material Finish</div>
			<div class="grid grid-cols-2 gap-1">
				{#each MATERIALS as label, idx (label)}
					<button
						type="button"
						onclick={() => (sarEffect = { ...sarEffect, material: idx })}
						class="rounded-lg border px-2 py-1 text-left {sarEffect.material === idx
							? 'border-violet-400 bg-violet-500/20 text-violet-300'
							: 'border-white/10 bg-slate-900/60'}"
					>
						{label}
					</button>
				{/each}
			</div>
		</div>

		<div>
			<div class="mb-1 text-[11px] font-semibold uppercase opacity-60">Lighting Rig</div>
			<div class="grid grid-cols-2 gap-1">
				{#each LIGHTINGS as label, idx (label)}
					<button
						type="button"
						onclick={() => (sarEffect = { ...sarEffect, lighting: idx })}
						class="rounded-lg border px-2 py-1 text-left {sarEffect.lighting === idx
							? 'border-violet-400 bg-violet-500/20 text-violet-300'
							: 'border-white/10 bg-slate-900/60'}"
					>
						{label}
					</button>
				{/each}
			</div>
		</div>

		<div class="space-y-2">
			<div>
				<div class="flex justify-between"><span>Holo Gain</span><span class="font-mono">{sarEffect.holo}%</span></div>
				<input type="range" min="0" max="200" bind:value={sarEffect.holo} class="w-full accent-violet-500" />
			</div>
			<div>
				<div class="flex justify-between"><span>Glass / Acrylic</span><span class="font-mono">{sarEffect.glass}%</span></div>
				<input type="range" min="0" max="200" bind:value={sarEffect.glass} class="w-full accent-violet-500" />
			</div>
			<div>
				<div class="flex justify-between"><span>Quicksand Shimmer</span><span class="font-mono">{sarEffect.sand}%</span></div>
				<input type="range" min="0" max="200" bind:value={sarEffect.sand} class="w-full accent-violet-500" />
			</div>
			<div>
				<div class="flex justify-between"><span>Parallax Depth</span><span class="font-mono">{sarEffect.depth}%</span></div>
				<input type="range" min="0" max="200" bind:value={sarEffect.depth} class="w-full accent-violet-500" />
			</div>
		</div>

		<div class="grid grid-cols-3 gap-1.5">
			<button
				type="button"
				onclick={handleSnapshotPng}
				class="flex items-center justify-center gap-1 rounded-xl bg-violet-500 py-2 font-semibold text-white hover:bg-violet-400"
			>
				<Download class="h-3.5 w-3.5" /> PNG
			</button>
			<button
				type="button"
				onclick={toggleRecordWebm}
				class="flex items-center justify-center gap-1 rounded-xl py-2 font-semibold {recording
					? 'bg-rose-500 text-white animate-pulse'
					: 'border border-violet-400/50 bg-violet-500/15 text-violet-300 hover:bg-violet-500/25'}"
			>
				<Video class="h-3.5 w-3.5" /> {recording ? 'Rec...' : 'WebM'}
			</button>
			<button
				type="button"
				onclick={handleExportSarJson}
				class="flex items-center justify-center gap-1 rounded-xl border border-violet-400/50 bg-violet-500/15 py-2 font-semibold text-violet-300 hover:bg-violet-500/25"
			>
				<Download class="h-3.5 w-3.5" /> JSON
			</button>
		</div>

		<div class="flex gap-1.5">
			<button
				type="button"
				onclick={saveToLibrary}
				class="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-white/15 bg-white/5 py-2 hover:bg-white/10"
			>
				<Save class="h-3.5 w-3.5 text-sky-400" /> Save to Library
			</button>
			<label class="flex flex-1 cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 py-2 hover:bg-white/5">
				<Upload class="h-3.5 w-3.5 text-violet-400" />
				<span>Import JSON</span>
				<input type="file" accept=".json,.sarcard.json" class="hidden" onchange={handleImportSarJson} />
			</label>
		</div>

		{#if savedCards.length > 0}
			<div class="space-y-1.5 border-t border-white/10 pt-2">
				<div class="text-[11px] font-semibold uppercase opacity-60">Saved Library ({savedCards.length})</div>
				{#each savedCards as card (card.id)}
					<div class="flex items-center justify-between rounded-lg border border-white/10 bg-slate-900/60 px-2 py-1.5">
						<button type="button" onclick={() => applySavedCard(card)} class="truncate text-left hover:text-violet-300">
							{card.name}
						</button>
						<button type="button" onclick={() => deleteFromLibrary(card.id)} class="p-0.5 text-rose-400 hover:bg-rose-500/20 rounded">
							<Trash2 class="h-3 w-3" />
						</button>
					</div>
				{/each}
			</div>
		{/if}
	</div>
</div>
