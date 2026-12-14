<script lang="ts">
	import { onDestroy, onMount } from 'svelte';
	import { Film, Play, Plus, Save, Square, Trash2, Video } from 'lucide-svelte';
	import type { ParamId, ParamValues } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	interface Keyframe {
		id: string;
		t: number;
		label: string;
		params: Partial<ParamValues>;
	}

	interface SavedTimeline {
		id: string;
		name: string;
		payload: { keyframes: Keyframe[]; loop: boolean };
	}

	let timelineName = $state('Intro Wave');
	let keyframes = $state<Keyframe[]>([
		{
			id: 'kf-0',
			t: 0,
			label: 'Neutral',
			params: { ParamAngleX: 0, ParamAngleY: 0, ParamAngleZ: 0, ParamMouthForm: 0.25 }
		},
		{
			id: 'kf-1',
			t: 1.0,
			label: 'Smile Tilt',
			params: { ParamAngleX: 14, ParamAngleY: 6, ParamAngleZ: -8, ParamMouthOpenY: 0.6, ParamMouthForm: 0.9 }
		},
		{
			id: 'kf-2',
			t: 2.2,
			label: 'Return',
			params: { ParamAngleX: 0, ParamAngleY: 0, ParamAngleZ: 0, ParamMouthOpenY: 0, ParamMouthForm: 0.35 }
		}
	]);
	let loop = $state(true);
	let playing = $state(false);
	let playhead = $state(0);
	let recording = $state(false);
	let savedList = $state<SavedTimeline[]>([]);
	let rafId = 0;
	let startMs = 0;
	let recorder: MediaRecorder | null = null;

	const duration = $derived(Math.max(0.5, ...keyframes.map((k) => k.t)));

	function captureKeyframe() {
		const nextT = Math.round((duration + 0.8) * 10) / 10;
		const snap: Partial<ParamValues> = {
			ParamAngleX: studio.liveParams.ParamAngleX,
			ParamAngleY: studio.liveParams.ParamAngleY,
			ParamAngleZ: studio.liveParams.ParamAngleZ,
			ParamEyeLOpen: studio.liveParams.ParamEyeLOpen,
			ParamEyeROpen: studio.liveParams.ParamEyeROpen,
			ParamEyeBallX: studio.liveParams.ParamEyeBallX,
			ParamEyeBallY: studio.liveParams.ParamEyeBallY,
			ParamMouthOpenY: studio.liveParams.ParamMouthOpenY,
			ParamMouthForm: studio.liveParams.ParamMouthForm,
			ParamBodyAngleX: studio.liveParams.ParamBodyAngleX
		};
		keyframes = [
			...keyframes,
			{ id: `kf-${Date.now()}`, t: nextT, label: `Pose ${keyframes.length + 1}`, params: snap }
		].sort((a, b) => a.t - b.t);
	}

	function removeKeyframe(id: string) {
		keyframes = keyframes.filter((k) => k.id !== id);
	}

	function sampleAt(t: number): Partial<ParamValues> {
		if (keyframes.length === 0) return {};
		const sorted = [...keyframes].sort((a, b) => a.t - b.t);
		if (t <= sorted[0].t) return { ...sorted[0].params };
		if (t >= sorted[sorted.length - 1].t) return { ...sorted[sorted.length - 1].params };

		let prev = sorted[0];
		let next = sorted[sorted.length - 1];
		for (let i = 0; i < sorted.length - 1; i++) {
			if (t >= sorted[i].t && t <= sorted[i + 1].t) {
				prev = sorted[i];
				next = sorted[i + 1];
				break;
			}
		}
		const span = Math.max(0.001, next.t - prev.t);
		const u = (t - prev.t) / span;
		// Smoothstep easeInOut
		const eased = u * u * (3 - 2 * u);
		const out: Partial<ParamValues> = {};
		const keys = new Set([...Object.keys(prev.params), ...Object.keys(next.params)]);
		for (const k of keys) {
			const pid = k as ParamId;
			const a = prev.params[pid] ?? studio.controlParams[pid] ?? 0;
			const b = next.params[pid] ?? studio.controlParams[pid] ?? 0;
			out[pid] = a + (b - a) * eased;
		}
		return out;
	}

	function stopPlayback() {
		cancelAnimationFrame(rafId);
		playing = false;
		studio.timelineOverride = null;
	}

	function tick(now: number) {
		if (!playing) return;
		const elapsed = (now - startMs) / 1000;
		if (elapsed >= duration) {
			if (loop) {
				startMs = now;
				playhead = 0;
			} else {
				playhead = duration;
				stopPlayback();
				return;
			}
		} else {
			playhead = elapsed;
		}
		studio.timelineOverride = sampleAt(playhead);
		rafId = requestAnimationFrame(tick);
	}

	function togglePlay() {
		if (playing) {
			stopPlayback();
			return;
		}
		playing = true;
		startMs = performance.now();
		rafId = requestAnimationFrame(tick);
	}

	function recordWebm() {
		if (recording && recorder) {
			recorder.stop();
			return;
		}
		const canvas = studio.liveCanvasEl;
		if (!canvas || typeof MediaRecorder === 'undefined') return;
		const stream = canvas.captureStream(60);
		const chunks: Blob[] = [];
		const mr = new MediaRecorder(stream, { mimeType: 'video/webm' });
		recorder = mr;
		recording = true;
		if (!playing) togglePlay();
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
			a.download = `${studio.characterId}-${timelineName.toLowerCase().replace(/\s+/g, '-')}.webm`;
			a.click();
			URL.revokeObjectURL(url);
		};
		mr.start();
		setTimeout(() => {
			if (mr.state === 'recording') mr.stop();
		}, Math.max(1500, Math.round(duration * 1000)));
	}

	async function refreshSaved() {
		try {
			const res = await fetch('/api/workspace/timelines');
			if (res.ok) {
				const data = await res.json();
				savedList = data.items ?? [];
			}
		} catch {
			// Offline
		}
	}

	async function saveTimeline() {
		await fetch('/api/workspace/timelines', {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ name: timelineName.trim() || 'Untitled', payload: { keyframes, loop } })
		}).catch(() => {});
		await refreshSaved();
	}

	async function deleteSaved(id: string) {
		await fetch(`/api/workspace/timelines/${encodeURIComponent(id)}`, { method: 'DELETE' }).catch(() => {});
		await refreshSaved();
	}

	onMount(() => {
		void refreshSaved();
	});

	onDestroy(stopPlayback);
</script>

<div class="space-y-3 text-xs">
	<div class="flex items-center justify-between">
		<span class="flex items-center gap-1.5 font-semibold">
			<Film class="h-3.5 w-3.5 text-sky-400" /> Keyframe Sequencer
		</span>
		<span class="font-mono text-[10px] opacity-70">{playhead.toFixed(2)}s / {duration.toFixed(1)}s</span>
	</div>

	<div class="flex gap-1.5">
		<input type="text" bind:value={timelineName} class="flex-1 rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-xs" />
		<button type="button" onclick={saveTimeline} title="Save to SQLite Workspace" class="rounded-lg border border-white/15 bg-white/5 px-2.5 py-1 hover:bg-white/10">
			<Save class="h-3.5 w-3.5 text-sky-400" />
		</button>
	</div>

	<div class="flex gap-1.5">
		<button
			type="button"
			onclick={togglePlay}
			class="flex flex-1 items-center justify-center gap-1 rounded-xl bg-sky-500 py-1.5 font-semibold text-white hover:bg-sky-400"
		>
			{#if playing}<Square class="h-3.5 w-3.5" /> Stop{:else}<Play class="h-3.5 w-3.5" /> Play{/if}
		</button>
		<button
			type="button"
			onclick={captureKeyframe}
			class="flex items-center gap-1 rounded-xl border border-white/15 bg-white/5 px-2.5 py-1.5 hover:bg-white/10"
		>
			<Plus class="h-3.5 w-3.5" /> Key
		</button>
		<button
			type="button"
			onclick={recordWebm}
			class="flex items-center gap-1 rounded-xl px-2.5 py-1.5 font-medium {recording
				? 'bg-rose-500 text-white animate-pulse'
				: 'border border-indigo-400/40 bg-indigo-500/15 text-indigo-300'}"
		>
			<Video class="h-3.5 w-3.5" /> {recording ? 'Rec' : '60fps'}
		</button>
	</div>

	<label class="flex items-center justify-between text-[11px]">
		<span>Loop Playback</span>
		<input type="checkbox" bind:checked={loop} class="accent-sky-500" />
	</label>

	<div class="space-y-1">
		{#each keyframes as kf (kf.id)}
			<div class="flex items-center justify-between rounded-lg border border-white/10 bg-slate-900/60 px-2 py-1.5">
				<div class="flex items-center gap-2">
					<span class="rounded bg-sky-500/20 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">{kf.t.toFixed(1)}s</span>
					<span>{kf.label}</span>
				</div>
				<button type="button" onclick={() => removeKeyframe(kf.id)} class="p-0.5 text-rose-400 hover:bg-rose-500/20 rounded">
					<Trash2 class="h-3 w-3" />
				</button>
			</div>
		{/each}
	</div>

	{#if savedList.length > 0}
		<div class="space-y-1 border-t border-white/10 pt-2">
			<div class="text-[10px] font-semibold uppercase opacity-60">Workspace DB ({savedList.length})</div>
			{#each savedList as item (item.id)}
				<div class="flex items-center justify-between rounded-lg border border-white/10 bg-slate-900/40 px-2 py-1">
					<button
						type="button"
						onclick={() => {
							timelineName = item.name;
							keyframes = item.payload.keyframes ?? [];
							loop = Boolean(item.payload.loop);
						}}
						class="truncate text-left hover:text-sky-300"
					>
						{item.name}
					</button>
					<button type="button" onclick={() => deleteSaved(item.id)} class="text-rose-400 p-0.5">
						<Trash2 class="h-3 w-3" />
					</button>
				</div>
			{/each}
		</div>
	{/if}
</div>
