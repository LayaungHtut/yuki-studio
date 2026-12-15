import { describe, expect, it } from 'vitest';
import {
	buildSandboxedPluginSrcdoc,
	createPluginRpcDispatcher,
	createSandboxNavigationGuard,
	createSandboxSessionId,
	PLUGIN_RPC_PROTOCOL,
	SANDBOX_NAVIGATED_EVENT
} from '../plugins/pluginSandboxBridge';
import {
	accessoryPartGeometry,
	accessoryPartId,
	augmentRigManifest,
	type WornAccessory
} from '../accessories/userAccessories';
import {
	applySarPointerDown,
	applySarPointerMove,
	applySarPointerUp,
	createSarPointerState
} from '../sarCard/sarCardInteraction';
import { Live2DPhysicsEngine } from '../engine/physics';
import { createDefaultParams, type PhysicsConfig } from '../types/live2d';
import {
	buildObsTransparentUrl,
	decodeParamValues,
	encodeParamValues
} from '../types/obsBridge';
import { parseRigManifest } from '../characters/parseRig';
import type { CharacterId } from '../characters/types';

describe('pluginSandboxBridge security & RPC', () => {
	it('injects strict CSP and strips disallowed <base> and <meta http-equiv> tags', () => {
		const raw =
			'<html><head><base href="https://evil.example/"><meta http-equiv="refresh" content="0;url=https://evil.example"></head><body>Hi</body></html>';
		const srcdoc = buildSandboxedPluginSrcdoc(raw, 'widget.html', 'dark', 'sess-1');
		expect(srcdoc).toContain('Content-Security-Policy');
		expect(srcdoc).not.toContain('evil.example');
		expect(srcdoc).toContain('window.LangCore');
	});

	it('enforces granted permissions on JSON-RPC calls', () => {
		const dispatcher = createPluginRpcDispatcher(
			{
				key: 'owner/repo:demo',
				repoSpec: 'owner/repo',
				id: 'demo',
				permissions: ['params:read']
			},
			{
				getParams: () => ({ ParamAngleX: 12 }),
				setParams: () => {},
				clearParams: () => {},
				triggerExpression: () => true,
				playTimeline: () => {}
			}
		);

		const readRes = dispatcher.handleMessage({
			protocol: PLUGIN_RPC_PROTOCOL,
			id: '1',
			method: 'params.get'
		});
		expect(readRes?.ok).toBe(true);
		expect((readRes?.result as Record<string, number>).ParamAngleX).toBe(12);

		const writeRes = dispatcher.handleMessage({
			protocol: PLUGIN_RPC_PROTOCOL,
			id: '2',
			method: 'params.set',
			payload: { patch: { ParamAngleX: 25 } }
		});
		expect(writeRes?.ok).toBe(false);
		expect(writeRes?.error).toContain('Permission denied');
	});

	it('revokes sandbox session on second load or matching pagehide event', () => {
		const sid = createSandboxSessionId();
		const guard = createSandboxNavigationGuard('<doc>', sid);
		expect(guard.recordLoad()).toBe('initial');
		expect(guard.isRevoked()).toBe(false);
		expect(
			guard.handleLifecycleMessage({
				protocol: PLUGIN_RPC_PROTOCOL,
				event: SANDBOX_NAVIGATED_EVENT,
				sessionId: sid
			})
		).toBe('navigated');
		expect(guard.isRevoked()).toBe(true);
	});
});

describe('userAccessories WebGL2 rig augmentation', () => {
	const mockRig = parseRigManifest(
		{
			modelName: 'TestRig',
			version: '2.0',
			schema: 2,
			canvasWidth: 1024,
			canvasHeight: 1024,
			neckPivot: [512, 460],
			headPivot: [512, 360],
			eyeLCenter: [450, 340],
			eyeRCenter: [574, 340],
			mouthCenter: [512, 410],
			parts: [
				{
					id: 'face_base',
					name: 'Face',
					nameZh: '脸',
					group: 'face',
					src: 'parts/face_base.png',
					zIndex: 10,
					pivot: [512, 360],
					bounds: { x: 350, y: 200, w: 324, h: 324 },
					meshCols: 4,
					meshRows: 4,
					visible: true,
					opacity: 1
				}
			]
		},
		'test-rig' as CharacterId,
		{ assetBaseUrl: '/model' }
	);

	it('augments rig manifest with head/body/float accessories and computes live geometry', () => {
		const worn: WornAccessory[] = [
			{
				key: 'abc123',
				libraryId: null,
				name: 'Crown',
				anchor: 'head',
				placement: { x: 0, y: 0, size: 2.0 },
				src: 'blob:test-crown',
				width: 400,
				height: 200
			}
		];
		const aug = augmentRigManifest(mockRig, worn);
		expect(aug.parts).toHaveLength(2);
		expect(aug.parts[1].id).toBe(accessoryPartId('head', 'abc123'));
		expect(aug.parts[1].zIndex).toBe(11);
		expect(aug.contentHash).toContain('prop_user_hat_abc123');

		const moved = accessoryPartGeometry(mockRig, {
			...worn[0],
			placement: { x: 0.5, y: -0.25, size: 1.5 }
		});
		expect(moved.bounds.w).toBeGreaterThan(0);
		expect(moved.bounds.h).toBeCloseTo(moved.bounds.w * 0.5, 4);
	});
});

describe('sarCardInteraction pointer lifecycle', () => {
	it('tracks hover, drag, and quick tap accurately', () => {
		const st = createSarPointerState();
		expect(applySarPointerDown(st, 1, 100, 100, 1000, 'mouse', 0)).toBe(true);
		expect(st.dragging).toBe(true);
		expect(applySarPointerMove(st, 1, 'mouse')).toBe(true);
		const up = applySarPointerUp(st, 1, 'mouse', 102, 101, 1120);
		expect(up).toEqual({ handled: true, isTap: true });
		expect(st.dragging).toBe(false);
	});
});

describe('Live2DPhysicsEngine & OBS bridge codec', () => {
	it('simulates hair physics response to head turn', () => {
		const engine = new Live2DPhysicsEngine();
		const params = createDefaultParams();
		params.ParamAngleX = 28;
		const cfg: PhysicsConfig = {
			enabled: true,
			hairStiffness: 1,
			hairDamping: 1,
			eyeJellyIntensity: 1,
			clothIntensity: 1,
			earBounce: 1,
			bustIntensity: 0.65,
			bustSoftness: 0.5,
			breathEnabled: true,
			breathSpeed: 1,
			breathAmp: 1,
			autoBlink: true,
			blinkInterval: 3.6,
			ledPulse: true
		};
		let out = engine.update(0.016, createDefaultParams(), cfg, true);
		params.ParamAngleX = 28;
		params.ParamAngleZ = 20;
		for (let i = 0; i < 15; i++) {
			out = engine.update(0.016, params, cfg, true);
		}
		expect(Math.abs(out.ParamHairFront)).toBeGreaterThan(0.01);
	});

	it('roundtrips OBS param arrays and builds transparent URL', () => {
		const p = createDefaultParams();
		p.ParamAngleX = 18.5;
		p.ParamMouthOpenY = 0.75;
		const encoded = encodeParamValues(p);
		const decoded = decodeParamValues(encoded);
		expect(decoded.ParamAngleX).toBeCloseTo(18.5, 3);
		expect(decoded.ParamMouthOpenY).toBeCloseTo(0.75, 3);

		const url = buildObsTransparentUrl({
			origin: 'http://localhost:5173',
			pathname: '/',
			characterId: 'langcore',
			lockView: true,
			view: { zoom: 1.2, panX: 0.1, panY: -0.05 }
		});
		expect(url).toContain('obs=1');
		expect(url).toContain('char=langcore');
	});
});
