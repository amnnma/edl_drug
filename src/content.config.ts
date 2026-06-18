import { defineCollection, z } from 'astro:content';
import { glob } from 'astro/loaders';

export const collections = {
  drugs: defineCollection({
    loader: glob({ pattern: '**/*.md', base: './src/content/docs/drugs' }),
    schema: z.object({
      title: z.string(),
      description: z.string().optional(),
    }),
  }),
  pages: defineCollection({
    loader: glob({ pattern: '**/*.md', base: './src/content/docs' }),
    schema: z.object({
      title: z.string(),
      description: z.string().optional(),
    }),
  }),
};
