<script lang="ts">
	import { Search, Sparkles, X } from 'lucide-svelte';
	import { EXPRESSION_PRESETS, VOWEL_PRESETS } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	interface CommandItem {
		id: string;
		category: string;
		label: string;
		keywords: string;
		run: () => void;
	}

	let query = $state('');
	let selectedIdx = $state(0);

	const allCommands = $derived.by((): CommandItem[] => {
		const items: CommandItem[] = [
			{
				id: 'mode-live2d',
				category: 'Mode',
				label: 'Switch to Live2D Studio',
				keywords: 'stage avatar live2d main',
				run: () => (studio.viewMode = 'live2d')
			},
			{
				id: 'mode-holo',
				category: 'Mode',
				label: 'Switch to Holo Card 3D Slab Studio',
				keywords: 'holo card slab 3d foil',
				run: () => (studio.viewMode = 'holo')
			},
			{
				id: 'mode-sar',
				category: 'Mode',
				label: 'Switch to SAR 3D Foil Card Studio',
				keywords: 'sar card foil shader tcg',
				run: () => (studio.viewMode = 'sar')
			},
			{
				id: 'mode-pet',
				category: 'Mode',
				label: 'Switch to Transparent Desktop Pet Mode',
				keywords: 'pet transparent overlay desktop',
				run: () => (studio.viewMode = 'pet')
			},
			{
				id: 'act-wireframe',
				category: 'Action',
				label: 'Toggle Mesh Wireframe (W)',
				keywords: 'mesh wireframe debug',
				run: () =>
					(studio.renderOptions = {
						...studio.renderOptions,
						showMeshWireframe: !studio.renderOptions.showMeshWireframe
					})
			},
			{
				id: 'act-reset-view',
				category: 'Action',
				label: 'Reset Camera Zoom & Pan (R)',
				keywords: 'reset camera zoom pan',
				run: () => studio.resetView()
			},
			{
				id: 'act-snapshot',
				category: 'Action',
				label: 'Capture PNG Snapshot',
				keywords: 'screenshot png photo',
				run: () => (studio.snapshotTick += 1)
			},
			{
				id: 'act-psd',
				category: 'Export',
				label: `Download Layered PSD (${studio.characterId})`,
				keywords: 'export psd photoshop cubism',
				run: () => {
					window.open(`/api/export/psd/${studio.characterId}`, '_blank');
				}
			},
			{
				id: 'act-kit',
				category: 'Export',
				label: `Download Cubism / VTS Kit ZIP (${studio.characterId})`,
				keywords: 'export cubism vts zip kit',
				run: () => {
					window.open(`/api/export/cubism-kit/${studio.characterId}`, '_blank');
				}
			}
		];

		for (const pack of studio.packs) {
			items.push({
				id: `char-${pack.id}`,
				category: 'Character',
				label: `Switch Character: ${pack.i18n.en.name}`,
				keywords: `${pack.id} ${pack.i18n['zh-CN'].name} ${pack.i18n.en.keywords}`,
				run: () => {
					studio.selectCharacter(pack.id);
					studio.viewMode = 'live2d';
				}
			});
		}

		for (const expr of EXPRESSION_PRESETS) {
			items.push({
				id: `expr-${expr.id}`,
				category: 'Expression',
				label: `Expression: ${expr.name} (${expr.nameZh})`,
				keywords: `${expr.id} ${expr.description}`,
				run: () => studio.applyExpression(expr.id)
			});
		}

		for (const v of VOWEL_PRESETS) {
			items.push({
				id: `vowel-${v.id}`,
				category: 'Viseme',
				label: `Mouth Shape: ${v.label} (${v.kana})`,
				keywords: `mouth vowel ${v.id}`,
				run: () => studio.applyVowel(v.id)
			});
		}

		return items;
	});

	const filtered = $derived.by(() => {
		const q = query.trim().toLowerCase();
		if (!q) return allCommands.slice(0, 20);
		return allCommands
			.filter(
				(c) =>
					c.label.toLowerCase().includes(q) ||
					c.category.toLowerCase().includes(q) ||
					c.keywords.toLowerCase().includes(q)
			)
			.slice(0, 24);
	});

	function execute(item: CommandItem) {
		item.run();
		studio.commandPaletteOpen = false;
		query = '';
		selectedIdx = 0;
	}

	function handleKeydown(e: KeyboardEvent) {
		if (!studio.commandPaletteOpen) return;
		if (e.key === 'Escape') {
			studio.commandPaletteOpen = false;
		} else if (e.key === 'ArrowDown') {
			e.preventDefault();
			selectedIdx = Math.min(filtered.length - 1, selectedIdx + 1);
		} else if (e.key === 'ArrowUp') {
			e.preventDefault();
			selectedIdx = Math.max(0, selectedIdx - 1);
		} else if (e.key === 'Enter' && filtered[selectedIdx]) {
			e.preventDefault();
			execute(filtered[selectedIdx]);
		}
	}
</script>

<svelte:window onkeydown={handleKeydown} />

{#if studio.commandPaletteOpen}
	<!-- svelte-ignore a11y_click_events_have_key_events -->
	<!-- svelte-ignore a11y_no_static_element_interactions -->
	<div
		class="fixed inset-0 z-50 flex items-start justify-center bg-black/65 pt-[12vh] px-4 backdrop-blur-sm"
		onclick={() => (studio.commandPaletteOpen = false)}
	>
		<div
			class="w-full max-w-xl overflow-hidden rounded-2xl border border-white/15 bg-slate-900/95 text-slate-100 shadow-2xl"
			onclick={(e) => e.stopPropagation()}
		>
			<div class="flex items-center gap-2 border-b border-white/10 px-4 py-3">
				<Search class="h-4 w-4 text-sky-400" />
				<input
					type="text"
					bind:value={query}
					oninput={() => (selectedIdx = 0)}
					placeholder="Search characters, expressions, modes, PSD/Cubism export..."
					class="flex-1 bg-transparent text-sm outline-none placeholder:text-slate-500"
				/>
				<button
					type="button"
					onclick={() => (studio.commandPaletteOpen = false)}
					class="rounded-md p-1 opacity-60 hover:bg-white/10 hover:opacity-100"
				>
					<X class="h-4 w-4" />
				</button>
			</div>

			<div class="max-h-80 overflow-y-auto p-2">
				{#if filtered.length === 0}
					<div class="py-8 text-center text-xs opacity-55">No matching commands.</div>
				{:else}
					{#each filtered as item, idx (item.id)}
						<button
							type="button"
							onclick={() => execute(item)}
							onmouseenter={() => (selectedIdx = idx)}
							class="flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-xs transition {idx ===
							selectedIdx
								? 'bg-sky-500/20 text-sky-300'
								: 'hover:bg-white/5'}"
						>
							<span class="flex items-center gap-2 truncate">
								<Sparkles class="h-3.5 w-3.5 shrink-0 opacity-60" />
								<span class="truncate">{item.label}</span>
							</span>
							<span class="rounded-md bg-white/10 px-1.5 py-0.5 text-[10px] opacity-70">
								{item.category}
							</span>
						</button>
					{/each}
				{/if}
			</div>
		</div>
	</div>
{/if}
