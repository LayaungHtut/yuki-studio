import { jsonb, pgTable, text, timestamp } from 'drizzle-orm/pg-core';

export const lookPresets = pgTable('look_presets', {
	id: text('id').primaryKey(),
	characterId: text('character_id').notNull(),
	name: text('name').notNull(),
	payload: jsonb('payload').notNull(),
	updatedAt: timestamp('updated_at').defaultNow().notNull()
});

export const sarCards = pgTable('sar_cards', {
	id: text('id').primaryKey(),
	name: text('name').notNull(),
	payload: jsonb('payload').notNull(),
	updatedAt: timestamp('updated_at').defaultNow().notNull()
});

export const stageScenes = pgTable('stage_scenes', {
	id: text('id').primaryKey(),
	name: text('name').notNull(),
	payload: jsonb('payload').notNull(),
	updatedAt: timestamp('updated_at').defaultNow().notNull()
});

export const timelines = pgTable('timelines', {
	id: text('id').primaryKey(),
	name: text('name').notNull(),
	payload: jsonb('payload').notNull(),
	updatedAt: timestamp('updated_at').defaultNow().notNull()
});
