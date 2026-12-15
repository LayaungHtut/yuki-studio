<script lang="ts">
	import { onDestroy } from 'svelte';
	import { ShieldAlert, X } from 'lucide-svelte';
	import { fetchSandboxPluginSource } from '../packages/githubPackageRepo';
	import type { LoadedSandboxPlugin } from '../packages/packageProtocol';
	import {
		buildSandboxedPluginSrcdoc,
		createPluginRpcDispatcher,
		createSandboxNavigationGuard,
		createSandboxSessionId,
		PLUGIN_RPC_PROTOCOL,
		readScopedPluginStorage,
		resolveEffectivePluginUiMode,
		writeScopedPluginStorage,
		type PluginRpcDispatcher,
		type SandboxNavigationGuard
	} from '../plugins/pluginSandboxBridge';
	import { EXPRESSION_PRESETS, type ParamId, type ParamValues } from '../types/live2d';
	import { studio } from '../stores/studio.svelte';

	interface ActiveSession {
		plugin: LoadedSandboxPlugin;
		sessionId: string;
		srcdoc: string;
		dispatcher: PluginRpcDispatcher;
		navGuard: SandboxNavigationGuard;
		iframeEl: HTMLIFrameElement | null;
		width: number;
		height: number;
		paramPatch: Partial<Record<ParamId, number>>;
		revokedReason: string | null;
	}

	let consentedKeys = $state<Record<string, boolean>>({});
	let pendingPlugin = $state<LoadedSandboxPlugin | null>(null);
	let sessions = $state<Record<string, ActiveSession>>({});
	let iframeRefs: Record<string, HTMLIFrameElement | null> = {};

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

	function getLocalStorage(): Storage | null {
		try {
			return typeof window !== 'undefined' ? window.localStorage : null;
		} catch {
			return null;
		}
	}

	function applyPluginParams(pluginKey: string, patch: Partial<Record<ParamId, number>>) {
		const sess = sessions[pluginKey];
		if (!sess) return;
		sess.paramPatch = { ...sess.paramPatch, ...patch };
		for (const [k, v] of Object.entries(patch)) {
			if (typeof v === 'number') {
				studio.setParam(k as ParamId, v);
			}
		}
	}

	function clearPluginParams(pluginKey: string) {
		const sess = sessions[pluginKey];
		if (!sess) return;
		sess.paramPatch = {};
		studio.resetParams();
	}

	function createSession(plugin: LoadedSandboxPlugin, rawSource: string): ActiveSession {
		const sessionId = createSandboxSessionId();
		const themeMode = studio.darkMode ? 'dark' : 'light';
		const srcdoc = buildSandboxedPluginSrcdoc(rawSource, plugin.entryPath, themeMode, sessionId);
		const navGuard = createSandboxNavigationGuard(srcdoc, sessionId);
		const dispatcher = createPluginRpcDispatcher(plugin, {
			getParams: () => ({ ...studio.liveParams }) as Partial<ParamValues>,
			setParams: (key, patch) => applyPluginParams(key, patch),
			clearParams: (key) => clearPluginParams(key),
			triggerExpression: (expressionId) => {
				const exists = EXPRESSION_PRESETS.some((e) => e.id === expressionId);
				if (!exists) return false;
				studio.applyExpression(expressionId);
				return true;
			},
			playTimeline: (_key, keyframes) => {
				if (keyframes.length > 0) {
					studio.timelineOverride = { ...keyframes[0].params };
				}
			},
			resizeWidget: (key, width, height) => {
				const s = sessions[key];
				if (s) {
					s.width = width;
					s.height = height;
				}
			},
			storageGet: (prefix, key) => readScopedPluginStorage(getLocalStorage, prefix, key),
			storageSet: (prefix, key, val) => writeScopedPluginStorage(getLocalStorage, prefix, key, val)
		});

		return {
			plugin,
			sessionId,
			srcdoc,
			dispatcher,
			navGuard,
			iframeEl: null,
			width: Math.min(360, plugin.widgetWidth || 280),
			height: Math.min(360, plugin.widgetHeight || 220),
			paramPatch: {},
			revokedReason: null
		};
	}

	async function approveAndLoad(plugin: LoadedSandboxPlugin) {
		consentedKeys = { ...consentedKeys, [plugin.key]: true };
		pendingPlugin = null;
		try {
			const rawSource = await fetchSandboxPluginSource(plugin);
			const session = createSession(plugin, rawSource);
			sessions = { ...sessions, [plugin.key]: session };
		} catch (err) {
			const msg = err instanceof Error ? err.message : 'Failed to load widget source.';
			const fallback = createSession(
				plugin,
				`<html><body style="color:#f87171;font-family:sans-serif;padding:12px">${msg.replace(/</g, '&lt;')}</body></html>`
			);
			fallback.dispatcher.revoke(msg);
			fallback.revokedReason = msg;
			sessions = { ...sessions, [plugin.key]: fallback };
		}
	}

	function closeWidget(key: string) {
		const sess = sessions[key];
		if (sess) {
			sess.dispatcher.revoke('Widget closed');
			const next = { ...sessions };
			delete next[key];
			sessions = next;
		}
		delete iframeRefs[key];
		studio.activeWidgetIds = studio.activeWidgetIds.filter((k) => k !== key);
	}

	function handleIframeLoad(key: string) {
		const sess = sessions[key];
		if (!sess) return;
		if (sess.navGuard.recordLoad() === 'navigated') {
			sess.dispatcher.revoke('Navigation attempt blocked');
			sess.revokedReason = 'Blocked unexpected navigation inside sandbox';
			closeWidget(key);
		}
	}

	function handleWindowMessage(e: MessageEvent) {
		if (!e.source) return;
		// Strictly bind incoming postMessage events to the exact registered iframe Window
		let matchedKey: string | null = null;
		for (const key of Object.keys(sessions)) {
			const frame = iframeRefs[key];
			if (frame && frame.contentWindow === e.source) {
				matchedKey = key;
				break;
			}
		}
		if (!matchedKey) return;

		const sess = sessions[matchedKey];
		if (!sess) return;

		if (sess.navGuard.handleLifecycleMessage(e.data) === 'navigated') {
			sess.dispatcher.revoke('Sandbox navigation detected');
			closeWidget(matchedKey);
			return;
		}

		const response = sess.dispatcher.handleMessage(e.data);
		if (response && iframeRefs[matchedKey]?.contentWindow) {
			iframeRefs[matchedKey]?.contentWindow?.postMessage(response, '*');
		}
	}

	// Push live telemetry ticks (~15Hz) to approved plugins with `params:read`
	const tickInterval =
		typeof window !== 'undefined'
			? window.setInterval(() => {
					for (const [key, sess] of Object.entries(sessions)) {
						if (sess.dispatcher.isRevoked()) continue;
						if (!sess.plugin.permissions.includes('params:read')) continue;
						const win = iframeRefs[key]?.contentWindow;
						if (!win) continue;
						try {
							win.postMessage(
								{
									protocol: PLUGIN_RPC_PROTOCOL,
									event: 'tick',
									payload: { params: studio.liveParams }
								},
								'*'
							);
						} catch {
							// Ignore detached iframe
						}
					}
				}, 66)
			: null;

	$effect(() => {
		for (const p of activeSandboxPlugins) {
			if (!consentedKeys[p.key] && pendingPlugin?.key !== p.key) {
				pendingPlugin = p;
			}
		}
	});

	onDestroy(() => {
		if (tickInterval !== null) clearInterval(tickInterval);
		for (const sess of Object.values(sessions)) {
			sess.dispatcher.revoke('Dock unmounted');
		}
	});
</script>

<svelte:window onmessage={handleWindowMessage} />

<!-- Floating Sandboxed Widget Dock -->
{#if activeSandboxPlugins.some((p) => consentedKeys[p.key] && sessions[p.key])}
	<div class="pointer-events-none fixed bottom-4 left-4 z-30 flex flex-wrap gap-3">
		{#each activeSandboxPlugins.filter((p) => consentedKeys[p.key] && sessions[p.key]) as plugin (plugin.key)}
			{@const sess = sessions[plugin.key]}
			{@const effectiveMode = resolveEffectivePluginUiMode(plugin)}
			{#if effectiveMode === 'widget'}
				<div
					class="pointer-events-auto overflow-hidden rounded-2xl border border-white/15 bg-slate-950/90 shadow-2xl backdrop-blur-xl"
					style="width: {sess.width}px;"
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
						bind:this={iframeRefs[plugin.key]}
						onload={() => handleIframeLoad(plugin.key)}
						title={plugin.name}
						sandbox="allow-scripts"
						srcdoc={sess.srcdoc}
						class="block w-full border-0 bg-slate-900"
						style="height: {sess.height}px;"
					></iframe>
				</div>
			{:else}
				<iframe
					bind:this={iframeRefs[plugin.key]}
					onload={() => handleIframeLoad(plugin.key)}
					title={plugin.name}
					sandbox="allow-scripts"
					srcdoc={sess.srcdoc}
					class="pointer-events-none h-0 w-0 border-0 opacity-0"
				></iframe>
			{/if}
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
				<strong>{p.name}</strong> from <code class="text-sky-300">{p.repoSpec}</code> wants to run inside a CSP-isolated sandboxed iframe with these permissions:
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
