<script lang="ts">
	import { ExternalLink, Package, Plus, Sparkles, Trash2, Upload } from 'lucide-svelte';
	import { fetchGitHubPackage } from '../packages/githubPackageRepo';
	import { registerRemoteCharacterPacks, unregisterRemoteCharacterPacks } from '../characters/registry';
	import { clearRepoPluginStorage } from '../plugins/pluginSandboxBridge';
	import type { ParamId } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	let repoInput = $state('Misakago/langcore-live2d-package-template');
	let loading = $state(false);
	let errorMsg = $state<string | null>(null);

	async function loadPackage() {
		const spec = repoInput.trim();
		if (!spec) return;
		loading = true;
		errorMsg = null;
		try {
			const pkg = await fetchGitHubPackage(spec);
			if (pkg.characters.length > 0) {
				registerRemoteCharacterPacks(pkg.characters);
			}
			const existingIdx = studio.loadedPackages.findIndex((p) => p.repo.spec === pkg.repo.spec);
			if (existingIdx >= 0) {
				studio.loadedPackages[existingIdx] = pkg;
			} else {
				studio.loadedPackages = [...studio.loadedPackages, pkg];
			}
		} catch (err) {
			errorMsg = err instanceof Error ? err.message : String(err);
		} finally {
			loading = false;
		}
	}

	function removePackage(repoSpec: string) {
		unregisterRemoteCharacterPacks(repoSpec);
		if (typeof window !== 'undefined') {
			clearRepoPluginStorage(() => window.localStorage, repoSpec);
		}
		studio.loadedPackages = studio.loadedPackages.filter((p) => p.repo.spec !== repoSpec);
	}

	function toggleWidget(key: string) {
		if (studio.activeWidgetIds.includes(key)) {
			studio.activeWidgetIds = studio.activeWidgetIds.filter((k) => k !== key);
		} else {
			studio.activeWidgetIds = [...studio.activeWidgetIds, key];
		}
	}

	function handleUploadAccessory(e: Event) {
		const input = e.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) return;
		const url = URL.createObjectURL(file);
		const key = Date.now().toString(16).slice(-8);
		const img = new Image();
		img.onload = () => {
			studio.wornAccessories = [
				...studio.wornAccessories,
				{
					key,
					libraryId: null,
					name: file.name.replace(/\.[^.]+$/, ''),
					anchor: 'head',
					placement: { x: 0, y: 0, size: 2.0 },
					src: url,
					width: img.naturalWidth || 512,
					height: img.naturalHeight || 512
				}
			];
		};
		img.onerror = () => URL.revokeObjectURL(url);
		img.src = url;
		input.value = '';
	}

	function updateAccessoryAnchor(key: string, anchor: 'head' | 'body' | 'float') {
		studio.wornAccessories = studio.wornAccessories.map((a) =>
			a.key === key ? { ...a, anchor } : a
		);
	}

	function updateAccessoryPlacement(key: string, patch: Partial<{ x: number; y: number; size: number }>) {
		studio.wornAccessories = studio.wornAccessories.map((a) =>
			a.key === key ? { ...a, placement: { ...a.placement, ...patch } } : a
		);
	}

	function removeAccessory(key: string) {
		studio.wornAccessories = studio.wornAccessories.filter((a) => a.key !== key);
	}
</script>

<div class="space-y-4 text-xs">
	<!-- Custom Worn Accessories -->
	<div class="space-y-2">
		<div class="flex items-center justify-between">
			<span class="flex items-center gap-1.5 font-semibold">
				<Sparkles class="h-3.5 w-3.5 text-sky-400" /> Worn Accessories ({studio.wornAccessories.length})
			</span>
		</div>
		<label class="flex cursor-pointer items-center justify-center gap-1.5 rounded-xl border border-dashed border-white/20 py-2 hover:bg-white/5">
			<Upload class="h-3.5 w-3.5 text-sky-400" />
			<span>Upload Transparent PNG Accessory</span>
			<input type="file" accept="image/png,image/webp" class="hidden" onchange={handleUploadAccessory} />
		</label>

		{#each studio.wornAccessories as acc (acc.key)}
			<div class="rounded-xl border border-white/10 bg-slate-900/60 p-2 space-y-1.5">
				<div class="flex items-center justify-between gap-2">
					<span class="truncate font-medium">{acc.name}</span>
					<div class="flex items-center gap-1">
						<select
							value={acc.anchor}
							onchange={(e) => updateAccessoryAnchor(acc.key, (e.currentTarget as HTMLSelectElement).value as 'head' | 'body' | 'float')}
							class="rounded border border-white/10 bg-slate-950 px-1 py-0.5 text-[10px]"
						>
							<option value="head">Head</option>
							<option value="body">Body</option>
							<option value="float">Float</option>
						</select>
						<button type="button" onclick={() => removeAccessory(acc.key)} class="p-1 text-rose-400">
							<Trash2 class="h-3.5 w-3.5" />
						</button>
					</div>
				</div>
				<div class="grid grid-cols-3 gap-1.5 text-[10px]">
					<label>
						<span>X</span>
						<input type="range" min="-2.5" max="2.5" step="0.05" value={acc.placement.x} oninput={(e) => updateAccessoryPlacement(acc.key, { x: Number((e.currentTarget as HTMLInputElement).value) })} class="w-full accent-sky-500" />
					</label>
					<label>
						<span>Y</span>
						<input type="range" min="-2.5" max="2.5" step="0.05" value={acc.placement.y} oninput={(e) => updateAccessoryPlacement(acc.key, { y: Number((e.currentTarget as HTMLInputElement).value) })} class="w-full accent-sky-500" />
					</label>
					<label>
						<span>Size</span>
						<input type="range" min="0.4" max="4.0" step="0.1" value={acc.placement.size} oninput={(e) => updateAccessoryPlacement(acc.key, { size: Number((e.currentTarget as HTMLInputElement).value) })} class="w-full accent-sky-500" />
					</label>
				</div>
			</div>
		{/each}
	</div>

	<!-- GitHub Packages & Plugins -->
	<div class="space-y-2 border-t border-white/10 pt-3">
		<div class="flex items-center gap-1.5 font-semibold">
			<Package class="h-3.5 w-3.5 text-sky-400" /> GitHub Packages (`?pkg=owner/repo`)
		</div>

		<div class="flex gap-1.5">
			<input
				type="text"
				bind:value={repoInput}
				placeholder="owner/repo[@ref]"
				class="flex-1 rounded-lg border border-white/10 bg-slate-900 px-2.5 py-1.5 text-xs outline-none focus:border-sky-500"
			/>
			<button
				type="button"
				disabled={loading}
				onclick={loadPackage}
				class="flex items-center gap-1 rounded-lg bg-sky-500 px-3 py-1.5 font-semibold text-white hover:bg-sky-400 disabled:opacity-50"
			>
				<Plus class="h-3.5 w-3.5" /> {loading ? '...' : 'Load'}
			</button>
		</div>

		{#if errorMsg}
			<div class="rounded-lg border border-rose-500/40 bg-rose-950/60 p-2 text-[11px] text-rose-200">
				{errorMsg}
			</div>
		{/if}

		<div class="space-y-2">
			{#each studio.loadedPackages as pkg (pkg.repo.spec)}
				<div class="rounded-xl border border-white/10 bg-slate-900/60 p-2.5 space-y-2">
					<div class="flex items-center justify-between">
						<a
							href={pkg.repo.repoUrl}
							target="_blank"
							rel="noreferrer"
							class="flex items-center gap-1 font-semibold text-sky-300 hover:underline truncate"
						>
							<span class="truncate">{pkg.repo.spec}</span>
							<ExternalLink class="h-3 w-3 shrink-0" />
						</a>
						<button
							type="button"
							onclick={() => removePackage(pkg.repo.spec)}
							class="rounded p-1 text-rose-400 hover:bg-rose-500/20"
						>
							<Trash2 class="h-3.5 w-3.5" />
						</button>
					</div>

					{#if pkg.characters.length > 0}
						<div class="flex flex-wrap gap-1">
							{#each pkg.characters as c (c.id)}
								<button
									type="button"
									onclick={() => studio.selectCharacter(c.id)}
									class="rounded-md bg-sky-500/20 px-2 py-0.5 text-[10px] text-sky-300 hover:bg-sky-500/30"
								>
									Character: {c.i18n.en.name}
								</button>
							{/each}
						</div>
					{/if}

					{#if pkg.plugins.length > 0}
						<div class="space-y-1.5">
							{#each pkg.plugins as plugin (plugin.key)}
								{#if plugin.kind === 'sandbox'}
									<button
										type="button"
										onclick={() => toggleWidget(plugin.key)}
										class="w-full rounded-lg border px-2 py-1 text-left text-[11px] {studio.activeWidgetIds.includes(plugin.key)
											? 'border-amber-400 bg-amber-500/20 text-amber-200'
											: 'border-white/10 bg-slate-950/60 hover:bg-white/5'}"
									>
										Widget: {plugin.name} ({studio.activeWidgetIds.includes(plugin.key) ? 'Running' : 'Launch'})
									</button>
								{:else if plugin.kind === 'declarative'}
									<div class="flex flex-wrap gap-1">
										{#each plugin.expressions as expr (expr.key)}
											<button
												type="button"
												onclick={() => {
													for (const [k, v] of Object.entries(expr.params)) {
														if (typeof v === 'number') studio.setParam(k as ParamId, v);
													}
												}}
												class="rounded-md bg-violet-500/20 px-2 py-0.5 text-[10px] text-violet-200 hover:bg-violet-500/30"
											>
												{expr.label}
											</button>
										{/each}
									</div>
								{/if}
							{/each}
						</div>
					{/if}
				</div>
			{/each}
		</div>
	</div>
</div>
