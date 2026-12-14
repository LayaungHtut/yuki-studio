<script lang="ts">
	import { Link2, Plus, Trash2, Upload, Users } from 'lucide-svelte';
	import { MD3_BACKDROPS } from '../stage/md3Backdrops';
	import { MAX_GUESTS } from '../stage/cast';
	import type { CharacterId } from '../characters/types';
	import { studio } from '../stores/studio.svelte';

	let selectedGuestId = $state<string>(studio.packs[0]?.id ?? 'langcore');

	function handleUploadBg(e: Event) {
		const file = (e.currentTarget as HTMLInputElement).files?.[0];
		if (!file) return;
		const url = URL.createObjectURL(file);
		studio.renderOptions = {
			...studio.renderOptions,
			backgroundStyle: 'image',
			backgroundImageUrl: url
		};
	}
</script>

<div class="space-y-4 text-xs">
	<!-- Multi-Character Cast -->
	<div class="space-y-2">
		<div class="flex items-center justify-between">
			<span class="flex items-center gap-1.5 font-semibold">
				<Users class="h-3.5 w-3.5 text-sky-400" /> Multi-Character Cast ({studio.stageCast.guests.length}/{MAX_GUESTS})
			</span>
			<button
				type="button"
				onclick={() => studio.autoArrangeCast()}
				class="text-[11px] text-sky-400 hover:underline"
			>
				Auto-Arrange
			</button>
		</div>

		{#if studio.stageCast.guests.length < MAX_GUESTS}
			<div class="flex gap-1.5">
				<select
					bind:value={selectedGuestId}
					class="flex-1 rounded-lg border border-white/10 bg-slate-900 px-2 py-1.5 text-xs"
				>
					{#each studio.packs as pack (pack.id)}
						<option value={pack.id}>{pack.i18n.en.name}</option>
					{/each}
				</select>
				<button
					type="button"
					onclick={() => studio.addCastGuest(selectedGuestId as CharacterId)}
					class="flex items-center gap-1 rounded-lg bg-sky-500 px-2.5 py-1.5 font-medium text-white hover:bg-sky-400"
				>
					<Plus class="h-3.5 w-3.5" /> Add
				</button>
			</div>
		{/if}

		{#each studio.stageCast.guests as guest (guest.key)}
			<div class="rounded-xl border border-white/10 bg-slate-900/60 p-2.5 space-y-2">
				<div class="flex items-center justify-between">
					<span class="font-semibold">{guest.characterId}</span>
					<div class="flex items-center gap-1.5">
						<button
							type="button"
							onclick={() => studio.patchCastActor(guest.key, { linked: !guest.linked })}
							class="rounded px-1.5 py-0.5 text-[10px] {guest.linked
								? 'bg-sky-500/20 text-sky-300'
								: 'bg-white/10 opacity-60'}"
						>
							<Link2 class="inline h-3 w-3" /> {guest.linked ? 'Linked' : 'Idle'}
						</button>
						<button
							type="button"
							onclick={() => studio.patchCastActor(guest.key, { mirror: !guest.mirror })}
							class="rounded px-1.5 py-0.5 text-[10px] {guest.mirror
								? 'bg-violet-500/20 text-violet-300'
								: 'bg-white/10 opacity-60'}"
						>
							Mirror
						</button>
						<button
							type="button"
							onclick={() => studio.removeCastGuest(guest.key)}
							class="rounded p-1 text-rose-400 hover:bg-rose-500/20"
						>
							<Trash2 class="h-3.5 w-3.5" />
						</button>
					</div>
				</div>
				<div class="grid grid-cols-2 gap-2 text-[10px]">
					<label>
						<span>Offset X ({guest.offsetX.toFixed(2)})</span>
						<input
							type="range"
							min="-0.85"
							max="0.85"
							step="0.02"
							value={guest.offsetX}
							oninput={(e) =>
								studio.patchCastActor(guest.key, { offsetX: Number((e.currentTarget as HTMLInputElement).value) })}
							class="w-full accent-sky-500"
						/>
					</label>
					<label>
						<span>Scale ({guest.scale.toFixed(2)})</span>
						<input
							type="range"
							min="0.45"
							max="1.5"
							step="0.05"
							value={guest.scale}
							oninput={(e) =>
								studio.patchCastActor(guest.key, { scale: Number((e.currentTarget as HTMLInputElement).value) })}
							class="w-full accent-sky-500"
						/>
					</label>
				</div>
			</div>
		{/each}
	</div>

	<!-- MD3 Backdrops -->
	<div class="space-y-2">
		<div class="text-[11px] font-semibold uppercase tracking-wider opacity-60">MD3 Backdrops</div>
		<div class="grid grid-cols-4 gap-1.5">
			{#each MD3_BACKDROPS as bg (bg.id)}
				<button
					type="button"
					title="{bg.role} ({bg.tone})"
					onclick={() =>
						(studio.renderOptions = {
							...studio.renderOptions,
							backgroundStyle: 'md3',
							backgroundColorId: bg.id
						})}
					class="h-8 rounded-lg border-2 transition {studio.renderOptions.backgroundStyle === 'md3' &&
					studio.renderOptions.backgroundColorId === bg.id
						? 'border-sky-400 scale-105'
						: 'border-white/15'}"
					style="background-color: {bg.color};"
				></button>
			{/each}
		</div>

		<label class="flex cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 py-2 hover:bg-white/5">
			<Upload class="h-3.5 w-3.5 text-sky-400" />
			<span>Upload Custom Backdrop Image</span>
			<input type="file" accept="image/*" class="hidden" onchange={handleUploadBg} />
		</label>
	</div>
</div>
