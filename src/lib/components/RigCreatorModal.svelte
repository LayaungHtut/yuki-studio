<script lang="ts">
	import { Sparkles, Upload, X } from 'lucide-svelte';
	import { loadBackendCharacterPacks } from '../characters/registry';
	import { studio } from '../stores/studio.svelte';

	let name = $state('');
	let charId = $state('');
	let accent = $state('#38bdf8');
	let files = $state<File[]>([]);
	let creating = $state(false);
	let errorMsg = $state<string | null>(null);
	let successMsg = $state<string | null>(null);

	function handleFileChange(e: Event) {
		const list = (e.currentTarget as HTMLInputElement).files;
		if (!list) return;
		files = Array.from(list);
		if (!name && files[0]) {
			const base = files[0].name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ');
			name = base.slice(0, 24);
		}
		if (!charId && name) {
			charId = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'custom-rig';
		}
	}

	async function handleCreate() {
		if (!files.length || !charId.trim()) return;
		creating = true;
		errorMsg = null;
		successMsg = null;
		try {
			const fd = new FormData();
			fd.append('name', name.trim() || charId.trim());
			fd.append('char_id', charId.trim());
			fd.append('accent', accent);
			for (const f of files) {
				fd.append('files', f);
			}
			const res = await fetch('/api/rig/create', { method: 'POST', body: fd });
			const data = await res.json();
			if (!res.ok || !data.ok) {
				throw new Error(data.detail ?? data.error ?? `HTTP ${res.status}`);
			}
			await loadBackendCharacterPacks();
			studio.selectCharacter(data.id);
			studio.viewMode = 'live2d';
			successMsg = `Created "${data.id}" with ${data.partCount} auto-trimmed RGBA layers!`;
			setTimeout(() => {
				studio.rigCreatorOpen = false;
				successMsg = null;
				files = [];
			}, 900);
		} catch (err) {
			errorMsg = err instanceof Error ? err.message : String(err);
		} finally {
			creating = false;
		}
	}
</script>

{#if studio.rigCreatorOpen}
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div
		class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
		onclick={() => (studio.rigCreatorOpen = false)}
	>
		<div
			class="w-full max-w-lg rounded-2xl border border-white/15 bg-slate-900 p-5 text-slate-100 shadow-2xl space-y-4 text-xs"
			onclick={(e) => e.stopPropagation()}
		>
			<div class="flex items-center justify-between">
				<div class="flex items-center gap-2 text-sm font-semibold">
					<Sparkles class="h-4 w-4 text-sky-400" />
					<span>FastAPI In-Browser Rig Creator</span>
				</div>
				<button
					type="button"
					onclick={() => (studio.rigCreatorOpen = false)}
					class="rounded-lg p-1 opacity-60 hover:bg-white/10 hover:opacity-100"
				>
					<X class="h-4 w-4" />
				</button>
			</div>

			<p class="text-[11px] opacity-70">
				Upload transparent PNG layers (e.g. <code>hair_back.png</code>, <code>body.png</code>, <code>face.png</code>, <code>eye_l.png</code>, <code>mouth.png</code>, <code>bangs.png</code>). Python Pillow auto-trims transparent bounds, infers z-order & pivots, and loads your character live!
			</p>

			<div class="grid grid-cols-2 gap-2">
				<label class="space-y-1">
					<span class="opacity-70">Character Name</span>
					<input type="text" bind:value={name} placeholder="My Character" class="w-full rounded-lg border border-white/10 bg-slate-950 px-2.5 py-1.5" />
				</label>
				<label class="space-y-1">
					<span class="opacity-70">Character ID (slug)</span>
					<input type="text" bind:value={charId} placeholder="my-character" class="w-full rounded-lg border border-white/10 bg-slate-950 px-2.5 py-1.5 font-mono" />
				</label>
			</div>

			<label class="flex cursor-pointer flex-col items-center justify-center gap-1.5 rounded-xl border border-dashed border-sky-400/40 bg-sky-500/5 py-6 hover:bg-sky-500/10">
				<Upload class="h-5 w-5 text-sky-400" />
				<span class="font-medium">
					{files.length > 0 ? `${files.length} PNG layer(s) selected` : 'Select Transparent PNG Layers'}
				</span>
				<span class="text-[10px] opacity-60">Multiple PNG/WebP files supported</span>
				<input type="file" accept="image/png,image/webp" multiple class="hidden" onchange={handleFileChange} />
			</label>

			{#if errorMsg}
				<div class="rounded-lg border border-rose-500/40 bg-rose-950/60 p-2 text-rose-200">{errorMsg}</div>
			{/if}
			{#if successMsg}
				<div class="rounded-lg border border-emerald-500/40 bg-emerald-950/60 p-2 text-emerald-200">{successMsg}</div>
			{/if}

			<div class="flex justify-end gap-2">
				<button
					type="button"
					onclick={() => (studio.rigCreatorOpen = false)}
					class="rounded-xl border border-white/15 px-4 py-2 hover:bg-white/10"
				>
					Cancel
				</button>
				<button
					type="button"
					disabled={creating || files.length === 0 || !charId.trim()}
					onclick={handleCreate}
					class="rounded-xl bg-sky-500 px-4 py-2 font-semibold text-white hover:bg-sky-400 disabled:opacity-50"
				>
					{creating ? 'Building Rig...' : 'Build & Load Live Rig'}
				</button>
			</div>
		</div>
	</div>
{/if}
