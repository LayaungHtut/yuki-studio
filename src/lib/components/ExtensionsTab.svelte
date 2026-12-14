<script lang="ts">
	import { ExternalLink, Package, Plus, Trash2 } from 'lucide-svelte';
	import { fetchGitHubPackage } from '../packages/githubPackageRepo';
	import { registerRemoteCharacterPacks, unregisterRemoteCharacterPacks } from '../characters/registry';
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
		studio.loadedPackages = studio.loadedPackages.filter((p) => p.repo.spec !== repoSpec);
	}
</script>

<div class="space-y-3 text-xs">
	<div class="flex items-center gap-1.5 font-semibold">
		<Package class="h-3.5 w-3.5 text-sky-400" /> GitHub Packages (`?pkg=owner/repo`)
	</div>
	<p class="text-[11px] opacity-65">
		Load community Live2D characters, accessories, declarative expressions, and sandboxed plugins directly from any public GitHub repo.
	</p>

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
			<div class="rounded-xl border border-white/10 bg-slate-900/60 p-2.5 space-y-1.5">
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
				<div class="flex flex-wrap gap-1.5 text-[10px] opacity-75">
					<span>{pkg.characters.length} chars</span>
					<span>·</span>
					<span>{pkg.accessories.length} accessories</span>
					<span>·</span>
					<span>{pkg.plugins.length} plugins</span>
				</div>
				{#if pkg.characters.length > 0}
					<div class="flex flex-wrap gap-1 pt-1">
						{#each pkg.characters as c (c.id)}
							<button
								type="button"
								onclick={() => studio.selectCharacter(c.id)}
								class="rounded-md bg-sky-500/20 px-2 py-0.5 text-[10px] text-sky-300 hover:bg-sky-500/30"
							>
								Use {c.i18n.en.name}
							</button>
						{/each}
					</div>
				{/if}
			</div>
		{/each}
	</div>
</div>
