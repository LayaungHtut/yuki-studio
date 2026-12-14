<script lang="ts">
	import { Download, Upload } from 'lucide-svelte';
	import {
		fitLookToRig,
		parsePreset,
		serializePreset,
		type LookPreset
	} from '../engine/lookPresetIo';
	import { PARAM_DEFINITIONS, type ParamId, type VowelPreset } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	let statusMsg = $state<string | null>(null);

	function buildCurrentLook(): LookPreset {
		return {
			label: `${studio.currentPack.i18n.en.name} Look`,
			params: { ...studio.controlParams },
			activeExpressionId: studio.activeExpressionId,
			activeVowelId: (studio.activeVowelId as VowelPreset['id']) ?? null,
			partStates: { ...studio.partStates },
			physicsConfig: { ...studio.physicsConfig }
		};
	}

	function exportLook() {
		const json = serializePreset(buildCurrentLook());
		const blob = new Blob([json], { type: 'application/json' });
		const url = URL.createObjectURL(blob);
		const a = document.createElement('a');
		a.href = url;
		a.download = `${studio.characterId}-look-preset.json`;
		a.click();
		URL.revokeObjectURL(url);
		statusMsg = 'Exported look preset';
	}

	async function importLook(e: Event) {
		const file = (e.currentTarget as HTMLInputElement).files?.[0];
		if (!file) return;
		try {
			const incoming = parsePreset(await file.text());
			const { preset } = fitLookToRig(incoming, buildCurrentLook(), PARAM_DEFINITIONS);
			studio.setTrackingMode('manual');
			for (const [k, v] of Object.entries(preset.params)) {
				if (typeof v === 'number') studio.setParam(k as ParamId, v);
			}
			studio.physicsConfig = { ...studio.physicsConfig, ...preset.physicsConfig };
			studio.partStates = { ...studio.partStates, ...preset.partStates };
			statusMsg = `Applied "${preset.label}"`;
		} catch (err) {
			statusMsg = err instanceof Error ? err.message : 'Invalid look preset';
		}
		(e.currentTarget as HTMLInputElement).value = '';
	}
</script>

<div class="space-y-1.5">
	<div class="text-[11px] font-semibold uppercase tracking-wider opacity-60">Look Presets (.json)</div>
	<div class="flex gap-1.5 text-xs">
		<button
			type="button"
			onclick={exportLook}
			class="flex flex-1 items-center justify-center gap-1 rounded-lg border border-white/10 bg-slate-900/70 py-1.5 hover:bg-white/10"
		>
			<Download class="h-3.5 w-3.5 text-sky-400" /> Save Look
		</button>
		<label class="flex flex-1 cursor-pointer items-center justify-center gap-1 rounded-lg border border-white/10 bg-slate-900/70 py-1.5 hover:bg-white/10">
			<Upload class="h-3.5 w-3.5 text-sky-400" /> Load Look
			<input type="file" accept=".json" class="hidden" onchange={importLook} />
		</label>
	</div>
	{#if statusMsg}
		<p class="text-[10px] text-sky-300">{statusMsg}</p>
	{/if}
</div>
