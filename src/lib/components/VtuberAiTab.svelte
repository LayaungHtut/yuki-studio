<script lang="ts">
	import { Bot, Radio, Send } from 'lucide-svelte';
	import { studio } from '../stores/studio.svelte';

	interface ChatMsg {
		id: string;
		role: 'user' | 'ai' | 'viewer';
		author: string;
		text: string;
		expression?: string;
	}

	let provider = $state<'local' | 'ollama' | 'openai' | 'gemini'>('local');
	let model = $state('');
	let endpoint = $state('');
	let apiKey = $state('');
	let input = $state('');
	let sending = $state(false);
	let autoSpeak = $state(true);

	let messages = $state<ChatMsg[]>([
		{
			id: 'welcome',
			role: 'ai',
			author: 'Yuki',
			text: 'Hi! Chat with me here or connect Ollama / OpenAI / Gemini — I react with live expressions and gestures!',
			expression: 'happy'
		}
	]);

	function speakBrowser(text: string) {
		if (!autoSpeak || typeof window === 'undefined' || !('speechSynthesis' in window)) return;
		window.speechSynthesis.cancel();
		const utt = new SpeechSynthesisUtterance(text);
		utt.rate = 1.05;
		window.speechSynthesis.speak(utt);
	}

	async function sendChat() {
		const trimmed = input.trim();
		if (!trimmed || sending) return;
		input = '';
		messages = [...messages, { id: `u-${Date.now()}`, role: 'user', author: 'You', text: trimmed }];
		sending = true;
		try {
			const res = await fetch('/api/ai/chat', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					message: trimmed,
					persona: studio.currentPack.i18n.en.name,
					provider,
					model: model.trim(),
					endpoint: endpoint.trim(),
					apiKey: apiKey.trim()
				})
			});
			const data = await res.json();
			if (data.ok) {
				if (data.expression) studio.applyExpression(data.expression);
				messages = [
					...messages,
					{
						id: `a-${Date.now()}`,
						role: 'ai',
						author: studio.currentPack.i18n.en.name,
						text: data.reply,
						expression: data.expression
					}
				];
				speakBrowser(data.reply);
			}
		} catch (err) {
			messages = [
				...messages,
				{
					id: `e-${Date.now()}`,
					role: 'ai',
					author: 'System',
					text: err instanceof Error ? err.message : 'AI request failed'
				}
			];
		} finally {
			sending = false;
		}
	}

	async function simulateViewerChat() {
		const sample = 'OMG that Live2D physics looks so smooth!!';
		messages = [...messages, { id: `v-${Date.now()}`, role: 'viewer', author: 'TwitchViewer42', text: sample }];
		try {
			const res = await fetch('/api/ai/stream-chat', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ platform: 'twitch', author: 'TwitchViewer42', text: sample })
			});
			const data = await res.json();
			if (data.ok) {
				if (data.expression) studio.applyExpression(data.expression);
				messages = [
					...messages,
					{
						id: `av-${Date.now()}`,
						role: 'ai',
						author: studio.currentPack.i18n.en.name,
						text: data.reply,
						expression: data.expression
					}
				];
				speakBrowser(data.reply);
			}
		} catch {
			// Ignore offline
		}
	}
</script>

<div class="flex h-full flex-col gap-2.5 text-xs">
	<div class="flex items-center justify-between">
		<span class="flex items-center gap-1.5 font-semibold">
			<Bot class="h-3.5 w-3.5 text-sky-400" /> AI VTuber Brain
		</span>
		<label class="flex items-center gap-1 text-[10px]">
			<input type="checkbox" bind:checked={autoSpeak} class="accent-sky-500" />
			<span>TTS</span>
		</label>
	</div>

	<div class="grid grid-cols-2 gap-1.5">
		<select bind:value={provider} class="rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-[11px]">
			<option value="local">Local Persona (Free)</option>
			<option value="ollama">Ollama (Local LLM)</option>
			<option value="openai">OpenAI Compatible</option>
			<option value="gemini">Google Gemini</option>
		</select>
		<input
			type="text"
			bind:value={model}
			placeholder={provider === 'ollama' ? 'llama3.2' : provider === 'gemini' ? 'gemini-2.0-flash' : 'Model'}
			disabled={provider === 'local'}
			class="rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-[11px] disabled:opacity-40"
		/>
	</div>

	{#if provider !== 'local'}
		<div class="grid grid-cols-2 gap-1.5">
			<input type="text" bind:value={endpoint} placeholder="Custom Endpoint (opt)" class="rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-[10px]" />
			<input type="password" bind:value={apiKey} placeholder="API Key (or env)" class="rounded-lg border border-white/10 bg-slate-900 px-2 py-1 text-[10px]" />
		</div>
	{/if}

	<div class="max-h-56 flex-1 space-y-1.5 overflow-y-auto rounded-xl border border-white/10 bg-slate-900/50 p-2">
		{#each messages as msg (msg.id)}
			<div
				class="rounded-lg px-2.5 py-1.5 text-[11px] {msg.role === 'user'
					? 'bg-sky-500/20 text-sky-100 ml-4'
					: msg.role === 'viewer'
						? 'bg-purple-500/20 text-purple-100'
						: 'bg-white/5 text-slate-200 mr-4'}"
			>
				<div class="mb-0.5 flex items-center justify-between text-[10px] opacity-65">
					<span class="font-semibold">{msg.author}</span>
					{#if msg.expression}
						<span class="rounded bg-white/10 px-1 font-mono">{msg.expression}</span>
					{/if}
				</div>
				<div>{msg.text}</div>
			</div>
		{/each}
	</div>

	<div class="flex gap-1.5">
		<input
			type="text"
			bind:value={input}
			onkeydown={(e) => {
				if (e.key === 'Enter') void sendChat();
			}}
			placeholder="Talk to your Live2D avatar..."
			class="flex-1 rounded-lg border border-white/10 bg-slate-900 px-2.5 py-1.5 text-xs outline-none focus:border-sky-500"
		/>
		<button
			type="button"
			disabled={sending}
			onclick={sendChat}
			class="rounded-lg bg-sky-500 px-3 py-1.5 text-white hover:bg-sky-400 disabled:opacity-50"
		>
			<Send class="h-3.5 w-3.5" />
		</button>
	</div>

	<button
		type="button"
		onclick={simulateViewerChat}
		class="flex w-full items-center justify-center gap-1.5 rounded-lg border border-purple-400/40 bg-purple-500/15 py-1.5 text-[11px] text-purple-200 hover:bg-purple-500/25"
	>
		<Radio class="h-3.5 w-3.5" /> Test Live Stream Chat Reaction
	</button>
</div>
