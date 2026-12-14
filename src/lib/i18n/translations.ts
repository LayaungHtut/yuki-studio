export type Locale = 'zh-CN' | 'zh-TW' | 'en' | 'ja' | 'ko';

export const LOCALES: readonly { id: Locale; label: string }[] = [
	{ id: 'en', label: 'English' },
	{ id: 'zh-CN', label: '简体中文' },
	{ id: 'zh-TW', label: '繁體中文' },
	{ id: 'ja', label: '日本語' },
	{ id: 'ko', label: '한국어' }
];
