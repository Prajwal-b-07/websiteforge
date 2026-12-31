/**
 * Centralized WebsiteForge Branding Configuration.
 * Allows future updates to product name, tagline, logo, and metadata
 * without hardcoding strings across components.
 */

export const BRANDING = {
  name: 'WebsiteForge',
  tagline: 'Futuristic AI Website Builder',
  description:
    'Create complete, responsive, SEO & GEO-optimized multi-page websites from natural language with autonomous AI agents.',
  logoAlt: 'WebsiteForge Logo',
  accentDefault: '#7657F6',
  copyright: 'WebsiteForge',
} as const;
