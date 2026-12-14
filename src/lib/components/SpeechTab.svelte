<script lang="ts">
	import { onDestroy } from 'svelte';
	import { Play, Square, Volume2 } from 'lucide-svelte';
	import { buildVisemeTimeline, findSegmentAt, type VisemeTimeline } from '../engine/viseme';
	import { VOWEL_PRESETS } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	let text = $state('Hello! Welcome to Yuki Studio powered by SvelteKit 5 and Python FastAPI.');
	let rate = $state(1.0);
	let speakAudio = $state(true);
	let speaking = $state(false);
	let activeViseme = $state('REST');
	let rafId = 0;
	let startMs = 0;
	let currentTimeline: VisemeTimeline | null = null;

	function stopSpeech() {
		cancelAnimationFrame(rafId);
		if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
			window.speechSynthesis.cancel();
		}
		speaking = false;
		activeViseme = 'REST';
		currentTimeline = null;
		studio.speechMouthOverride = null;
	}

	function tickVisemes(now: number) {
		if (!speaking || !currentTimeline) return;
		const elapsed = now - startMs;
		if (elapsed >= currentTimeline.totalMs) {
			stopSpeech();
			return;
		}
		const seg = findSegmentAt(currentTimeline, elapsed);
		const vid = seg?.viseme ?? 'REST';
		activeViseme = vid;
		const preset = VOWEL_PRESETS.find((v) => v.id === vid);
		studio.speechMouthOverride = preset ? { ...preset.params } : null;
		rafId = requestAnimationFrame(tickVisemes);
	}

	async function startSpeech() {
		const trimmed = text.trim();
		if (!trimmed) return;
		stopSpeech();
		currentTimeline = await buildVisemeTimeline(trimmed, rate);
		speaking = true;
		startMs = performance.now();

		if (speakAudio && typeof window !== 'undefined' && 'speechSynthesis' in window) {
			const utt = new SpeechSynthesisUtterance(trimmed);
			utt.rate = rate;
			window.speechSynthesis.speak(utt);
		}
		rafId = requestAnimationFrame(tickVisemes);
	}

	onDestroy(stopSpeech);
</script>

<div class="space-y-3 text-xs">
	<div class="flex items-center justify-between">
		<span class="flex items-center gap-1.5 font-semibold">
			<Volume2 class="h-3.5 w-3.5 text-sky-400" /> TTS & AIUEO Lip-Sync
		</span>
		<span class="rounded bg-sky-500/20 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
			{activeViseme}
		</span>
	</div>

	<textarea
		bind:value={text}
		rows="4"
		placeholder="Enter English, Chinese, or Japanese text..."
		class="w-full resize-none rounded-xl border border-white/10 bg-slate-900 p-2.5 text-xs outline-none focus:border-sky-500"
	></textarea>

	<div class="space-y-2">
		<div>
			<div class="mb-1 flex justify-between text-[11px]">
				<span>Speech Rate</span>
				<span class="font-mono">{rate.toFixed(2)}×</span>
			</div>
			<input type="range" min="0.6" max="1.8" step="0.05" bind:value={rate} class="w-full accent-sky-500" />
		</div>
		<label class="flex items-center justify-between">
			<span>Speak with Browser TTS</span>
			<input type="checkbox" bind:checked={speakAudio} class="accent-sky-500" />
		</label>
	</div>

	<div class="flex gap-1.5">
		<button
			type="button"
			onclick={startSpeech}
			class="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-sky-500 py-2 font-semibold text-white hover:bg-sky-400"
		>
			<Play class="h-3.5 w-3.5" /> Speak & Lip-Sync
		</button>
		{#if speaking}
			<button
				type="button"
				onclick={stopSpeech}
				class="flex items-center justify-center gap-1 rounded-xl bg-rose-500/20 px-3 py-2 text-rose-300 hover:bg-rose-500/30"
			>
				<Square class="h-3.5 w-3.5" /> Stop
			</button>
		{/if}
	</div>
</div>
