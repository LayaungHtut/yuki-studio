<script lang="ts">
	import { ShieldAlert, X } from 'lucide-svelte';
	import { fetchSandboxPluginSource } from '../packages/githubPackageRepo';
	import type { LoadedSandboxPlugin } from '../packages/packageProtocol';
	import type { ParamId } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	let consentedKeys = $state<Record<string, boolean>>({});
	let pendingPlugin = $state<LoadedSandboxPlugin | null>(null);
	let loadedHtmlByKey = $state<Record<string, string>>({});

	const activeSandboxPlugins = $derived.by(() => {
		const out: LoadedSandboxPlugin[] = [];
		for (const pkg of studio.loadedPackages) {
			for (const p of pkg.plugins) {
				if (p.kind === 'sandbox' && studio.activeWidgetIds.includes(p.key)) {
					out.push(p);
				}
			}
		}
		return out;
	});

	async function approveAndLoad(plugin: LoadedSandboxPlugin) {
		consentedKeys = { ...consentedKeys, [plugin.key]: true };
		pendingPlugin = null;
		try {
			const html = await fetchSandboxPluginSource(plugin);
			loadedHtmlByKey = { ...loadedHtmlByKey, [plugin.key]: html };
		} catch {
			loadedHtmlByKey = {
				...loadedHtmlByKey,
				[plugin.key]: '<html><body style="color:#f87171;font-family:sans-serif;padding:12px">Failed to load widget source.</body></html>'
			};
		}
	}

	function closeWidget(key: string) {
		studio.activeWidgetIds = studio.activeWidgetIds.filter((k) => k !== key);
	}

	function handleWindowMessage(e: MessageEvent) {
		const msg = e.data;
		if (!msg || typeof msg !== 'object' || msg.ns !== 'langcore-plugin') return;
		if (msg.type === 'setParam' && typeof msg.id === 'string' && typeof msg.value === 'number') {
			studio.setParam(msg.id as ParamId, msg.value);
		} else if (msg.type === 'triggerExpression' && typeof msg.id === 'string') {
			studio.applyExpression(msg.id);
		}
	}

	$effect(() => {
		for (const p of activeSandboxPlugins) {
			if (!consentedKeys[p.key] && pendingPlugin?.key !== p.key) {
				pendingPlugin = p;
			}
		}
	});
</script>

<svelte:window onmessage={handleWindowMessage} />

<!-- Floating Sandboxed Widget Dock -->
{#if activeSandboxPlugins.some((p) => consentedKeys[p.key])}
	<div class="pointer-events-none fixed bottom-4 left-4 z-30 flex flex-wrap gap-3">
		{#each activeSandboxPlugins.filter((p) => consentedKeys[p.key]) as plugin (plugin.key)}
			<div
				class="pointer-events-auto overflow-hidden rounded-2xl border border-white/15 bg-slate-950/90 shadow-2xl backdrop-blur-xl"
				style="width: {Math.min(360, plugin.widgetWidth || 280)}px;"
			>
				<div class="flex items-center justify-between border-b border-white/10 px-3 py-1.5 text-xs text-slate-200">
					<span class="truncate font-semibold">{plugin.name}</span>
					<button
						type="button"
						onclick={() => closeWidget(plugin.key)}
						class="rounded p-0.5 opacity-60 hover:bg-white/10 hover:opacity-100"
					>
						<X class="h-3.5 w-3.5" />
					</button>
				</div>
				<iframe
					title={plugin.name}
					sandbox="allow-scripts"
					srcdoc={loadedHtmlByKey[plugin.key] ?? '<body style="color:#94a3b8;font-family:sans-serif;padding:12px">Loading widget...</body>'}
					class="block w-full border-0 bg-slate-900"
					style="height: {Math.min(360, plugin.widgetHeight || 220)}px;"
				></iframe>
			</div>
		{/each}
	</div>
{/if}

<!-- Explicit User Permission Consent Modal -->
{#if pendingPlugin}
	{@const p = pendingPlugin}
	<div class="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
		<div class="w-full max-w-md rounded-2xl border border-amber-400/30 bg-slate-900 p-5 text-slate-100 shadow-2xl space-y-3">
			<div class="flex items-center gap-2 text-amber-300 font-semibold">
				<ShieldAlert class="h-5 w-5" />
				<span>Allow Sandboxed Widget Plugin?</span>
			</div>
			<p class="text-xs opacity-80">
				<strong>{p.name}</strong> from <code class="text-sky-300">{p.repoSpec}</code> wants to run inside a sandboxed iframe with these permissions:
			</p>
			<div class="flex flex-wrap gap-1">
				{#each p.permissions as perm (perm)}
					<span class="rounded-md bg-white/10 px-2 py-0.5 font-mono text-[10px]">{perm}</span>
				{/each}
			</div>
			<div class="flex gap-2 pt-2 text-xs">
				<button
					type="button"
					onclick={() => {
						closeWidget(p.key);
						pendingPlugin = null;
					}}
					class="flex-1 rounded-xl border border-white/15 py-2 hover:bg-white/10"
				>
					Cancel
				</button>
				<button
					type="button"
					onclick={() => approveAndLoad(p)}
					class="flex-1 rounded-xl bg-amber-500 py-2 font-semibold text-slate-950 hover:bg-amber-400"
				>
					Allow & Run
				</button>
			</div>
		</div>
	</div>
{/if}
