export type Locale = 'zh-CN' | 'zh-TW' | 'en' | 'ja' | 'ko';

export const LOCALES: readonly { id: Locale; short: string; label: string }[] = [
	{ id: 'en', short: 'EN', label: 'English' },
	{ id: 'zh-CN', short: '简', label: '简体中文' },
	{ id: 'zh-TW', short: '繁', label: '繁體中文' },
	{ id: 'ja', short: '日', label: '日本語' },
	{ id: 'ko', short: '한', label: '한국어' }
];

const DICT: Record<Locale, Record<string, string>> = {
	en: {
		studio: 'Studio',
		holo: 'Holo Card',
		sar: 'SAR 3D',
		pet: 'Pet',
		cursor: 'Cursor',
		demo: 'Demo',
		webcam: 'Webcam',
		iphone: 'iPhone',
		manual: 'Manual',
		creator: 'Rig Creator',
		bgm: 'BGM'
	},
	'zh-CN': {
		studio: '工作室',
		holo: '全息卡',
		sar: 'SAR 3D',
		pet: '桌宠',
		cursor: '跟随鼠标',
		demo: '演示',
		webcam: '摄像头',
		iphone: 'iPhone',
		manual: '手动',
		creator: '角色工坊',
		bgm: '音乐'
	},
	'zh-TW': {
		studio: '工作室',
		holo: '全息卡',
		sar: 'SAR 3D',
		pet: '桌寵',
		cursor: '跟隨滑鼠',
		demo: '演示',
		webcam: '攝影機',
		iphone: 'iPhone',
		manual: '手動',
		creator: '角色工坊',
		bgm: '音樂'
	},
	ja: {
		studio: 'スタジオ',
		holo: 'ホロカード',
		sar: 'SAR 3D',
		pet: 'ペット',
		cursor: 'カーソル',
		demo: 'デモ',
		webcam: 'カメラ',
		iphone: 'iPhone',
		manual: '手動',
		creator: 'リグ作成',
		bgm: 'BGM'
	},
	ko: {
		studio: '스튜디오',
		holo: '홀로 카드',
		sar: 'SAR 3D',
		pet: '데스크톱 펫',
		cursor: '커서',
		demo: '데모',
		webcam: '웹캠',
		iphone: 'iPhone',
		manual: '수동',
		creator: '리그 생성',
		bgm: 'BGM'
	}
};

export function t(locale: Locale, key: string): string {
	return DICT[locale]?.[key] ?? DICT.en[key] ?? key;
}
