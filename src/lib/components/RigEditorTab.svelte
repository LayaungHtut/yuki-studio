<script lang="ts">
	import { Save, Wrench } from 'lucide-svelte';
	import { studio } from '../stores/studio.svelte';

	let selectedPartId = $state('');
	let saveMsg = $state<string | null>(null);
	let saving = $state(false);

	const parts = $derived(studio.manifest?.parts ?? []);
	const selectedPart = $derived(parts.find((p) => p.id === selectedPartId) ?? parts[0] ?? null);

	$effect(() => {
		if (!selectedPartId && parts.length > 0) {
			selectedPartId = parts[0].id;
		}
	});

	function updateSelected(patch: {
		pivotX?: number;
		pivotY?: number;
		zIndex?: number;
		clipBy?: string;
	}) {
		if (!selectedPart || !studio.manifest) return;
		if (patch.pivotX !== undefined) selectedPart.pivot[0] = patch.pivotX;
		if (patch.pivotY !== undefined) selectedPart.pivot[1] = patch.pivotY;
		if (patch.zIndex !== undefined) selectedPart.zIndex = patch.zIndex;
		if (patch.clipBy !== undefined) {
			selectedPart.clipBy = patch.clipBy || undefined;
		}
		studio.rigEditTick += 1;
	}

	async function saveRigEdits() {
		if (!studio.manifest) return;
		saving = true;
		saveMsg = null;
		try {
			const res = await fetch(`/api/rig/update/${encodeURIComponent(studio.characterId)}`, {
				method: 'PUT',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					parts: studio.manifest.parts.map((p) => ({
						id: p.id,
						pivot: p.pivot,
						zIndex: p.zIndex,
						bounds: p.bounds,
						clipBy: p.clipBy ?? ''
					}))
				})
			});
			const data = await res.json();
			saveMsg = res.ok && data.ok ? 'Saved rig.json to FastAPI!' : (data.detail ?? 'Only custom rigs can be saved to disk');
		} catch (err) {
			saveMsg = err instanceof Error ? err.message : String(err);
		} finally {
			saving = false;
		}
	}
</script>

<div class="space-y-3 text-xs">
	<div class="flex items-center justify-between">
		<span class="flex items-center gap-1.5 font-semibold">
			<Wrench class="h-3.5 w-3.5 text-sky-400" /> Visual Rig Editor
		</span>
		<label class="flex items-center gap-1 text-[10px]">
			<input
				type="checkbox"
				checked={studio.renderOptions.showPivots}
				onchange={(e) =>
					(studio.renderOptions = {
						...studio.renderOptions,
						showPivots: (e.currentTarget as HTMLInputElement).checked
					})}
				class="accent-sky-500"
			/>
			<span>Show Pivots</span>
		</label>
	</div>

	<select
		bind:value={selectedPartId}
		class="w-full rounded-lg border border-white/10 bg-slate-900 px-2 py-1.5 text-xs"
	>
		{#each parts as p (p.id)}
			<option value={p.id}>{p.name} (z:{p.zIndex})</option>
		{/each}
	</select>

	{#if selectedPart}
		<div class="rounded-xl border border-white/10 bg-slate-900/60 p-2.5 space-y-2.5">
			<div>
				<div class="flex justify-between text-[11px]">
					<span>Pivot X</span>
					<span class="font-mono">{selectedPart.pivot[0].toFixed(1)}px</span>
				</div>
				<input
					type="range"
					min="0"
					max={studio.manifest?.canvasWidth ?? 1024}
					step="1"
					value={selectedPart.pivot[0]}
					oninput={(e) => updateSelected({ pivotX: Number((e.currentTarget as HTMLInputElement).value) })}
					class="w-full accent-sky-500"
				/>
			</div>
			<div>
				<div class="flex justify-between text-[11px]">
					<span>Pivot Y</span>
					<span class="font-mono">{selectedPart.pivot[1].toFixed(1)}px</span>
				</div>
				<input
					type="range"
					min="0"
					max={studio.manifest?.canvasHeight ?? 1024}
					step="1"
					value={selectedPart.pivot[1]}
					oninput={(e) => updateSelected({ pivotY: Number((e.currentTarget as HTMLInputElement).value) })}
					class="w-full accent-sky-500"
				/>
			</div>
			<div>
				<div class="flex justify-between text-[11px]">
					<span>Z-Index</span>
					<span class="font-mono">{selectedPart.zIndex}</span>
				</div>
				<input
					type="range"
					min="0"
					max="100"
					step="1"
					value={selectedPart.zIndex}
					oninput={(e) => updateSelected({ zIndex: Number((e.currentTarget as HTMLInputElement).value) })}
					class="w-full accent-sky-500"
				/>
			</div>
			<label class="block space-y-1">
				<span class="text-[11px] opacity-75">Clip Mask (`clipBy`)</span>
				<select
					value={selectedPart.clipBy ?? ''}
					onchange={(e) => updateSelected({ clipBy: (e.currentTarget as HTMLSelectElement).value })}
					class="w-full rounded-lg border border-white/10 bg-slate-950 px-2 py-1 text-xs"
				>
					<option value="">None</option>
					{#each parts as other (other.id)}
						{#if other.id !== selectedPart.id}
							<option value={other.id}>{other.id}</option>
						{/if}
					{/each}
				</select>
			</label>
		</div>
	{/if}

	<button
		type="button"
		disabled={saving}
		onclick={saveRigEdits}
		class="flex w-full items-center justify-center gap-1.5 rounded-xl bg-sky-500 py-2 font-semibold text-white hover:bg-sky-400 disabled:opacity-50"
	>
		<Save class="h-3.5 w-3.5" /> {saving ? 'Saving...' : 'Save rig.json (Custom Rigs)'}
	</button>
	{#if saveMsg}
		<p class="text-[10px] text-sky-300">{saveMsg}</p>
	{/if}
</div>
