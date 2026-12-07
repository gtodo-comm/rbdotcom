import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';
const writing = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/writing' }),
  schema: z.object({
    title: z.string(), date: z.coerce.date(), category: z.string(), excerpt: z.string().default(''),
    source: z.string().optional(), datedOriginal: z.boolean().default(false), minutes: z.number().default(1),
    series: z.number().optional(), audio: z.boolean().default(false),
  }),
});
export const collections = { writing };
