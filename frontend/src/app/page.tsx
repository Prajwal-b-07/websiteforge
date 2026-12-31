'use client';

import { useState } from 'react';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import {
  Zap,
  Brain,
  Map,
  Code2,
  Search,
  Globe,
  Archive,
  ArrowRight,
  CheckCircle2,
  Star,
  ChevronDown,
  Sparkles,
  Layers,
  ShieldCheck,
  Store,
  Stethoscope,
  GraduationCap,
  Rocket,
} from 'lucide-react';
import { LandingNav } from '@/components/layout/LandingNav';
import { BRANDING } from '@/config/branding';
import { TiltCard } from '@/components/ui/TiltCard';
import { AnimatedCounter } from '@/components/ui/AnimatedCounter';
import { Badge } from '@/components/ui/Badge';
import { cn } from '@/lib/utils';

const Hero3DScene = dynamic(
  () => import('@/components/three/Hero3DScene').then((m) => m.Hero3DScene),
  {
    ssr: false,
    loading: () => (
      <div className="w-full h-[360px] lg:h-[420px] flex items-center justify-center">
        <div className="w-56 h-56 rounded-full border border-[#00F5FF]/25 bg-[#141B2D]/40 animate-pulse" />
      </div>
    ),
  }
);

const SHOWCASE_TABS = [
  {
    id: 'brief',
    label: '1. AI Brief Analyzer',
    badge: 'NLP + 7-Field Profile',
    title: 'Turn plain-English business descriptions into structured site specs',
    desc: 'Paste a short paragraph or fill the 7-field form. WebsiteForge extracts business name, niche, target audience, location, services, brand tone, and goals — and asks targeted follow-up questions if anything is missing.',
    previewLines: [
      'business_name: "Artisan Hearth Bakery"',
      'niche: "bakery" | tone: "friendly"',
      'services: ["Sourdough Loaves", "Custom Cakes", "Catering"]',
      'status: "complete" → Ready for Content Plan',
    ],
  },
  {
    id: 'generator',
    label: '2. Website Generator',
    badge: '5 Semantic Pages',
    title: 'Compose responsive HTML5, CSS & JSON-LD structured data automatically',
    desc: 'Generates a complete multi-page site (Home, About, Services, Contact, FAQ) with single H1 hierarchy, responsive sticky navbar, schema markup, and full version history with diff & restore.',
    previewLines: [
      'Generated: /home, /about, /services, /contact, /faq',
      'Embedded: LocalBusiness + FAQPage JSON-LD',
      'Version Control: v1 snapshot created & diff-ready',
      'Export: Portable offline-linked ZIP package',
    ],
  },
  {
    id: 'analysis',
    label: '3. SEO & GEO Audit',
    badge: '8 SEO + 6 GEO Rules',
    title: 'Transparent, deterministic rule compliance & AI-assisted GEO suggestions',
    desc: 'Audits every page with weighted scoring (High=3, Medium=2, Low=1), surfaces expandable fix guidance, and lets you approve safe patches directly into a new page version.',
    previewLines: [
      'SEO Rules (8): TITLE_LENGTH, META_DESC, H1_COUNT, IMG_ALT...',
      'GEO Rules (6): ANSWER_FIRST, ENTITY_CLARITY, FAQ_COVERAGE...',
      'Formula: 100 * sum(w_i * pass_i) / sum(w_i)',
      'Notice: Compliance metrics only — no ranking guarantees',
    ],
  },
];

const FAQ_ITEMS = [
  {
    q: 'How does WebsiteForge handle my business brief?',
    a: 'You can enter structured details across 7 fields or write a natural-language description. Our AI service validates the extracted profile with Pydantic schemas and requests follow-up details if core fields are missing.',
  },
  {
    q: 'Do SEO and GEO scores guarantee Google rankings or AI citations?',
    a: 'No. Scores represent compliance with documented SEO (8 rules) and GEO (6 rules) guidelines. They are transparent engineering audits and do not predict search rankings or guarantee AI citations.',
  },
  {
    q: 'Can I edit the generated HTML, metadata, and revert changes?',
    a: 'Yes. The Website Editor provides section-level and raw HTML editing, live desktop/tablet/mobile iframe preview, unified HTML diffs, and one-click version restore.',
  },
  {
    q: 'Can I export my website and host it anywhere?',
    a: 'Yes. One-click ZIP export packages all generated HTML pages with offline relative links ready for static hosting on Netlify, Vercel, Cloudflare Pages, or any web server.',
  },
];

export default function LandingPage() {
  const [activeStep, setActiveStep] = useState(0);
  const [activeTab, setActiveTab] = useState('brief');
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const selectedShowcase =
    SHOWCASE_TABS.find((t) => t.id === activeTab) || SHOWCASE_TABS[0];

  return (
    <div className="min-h-screen bg-[var(--bg-main)] text-[#F5F7FF] relative overflow-x-clip">
      {/* Ambient Neon Lighting */}
      <div className="pointer-events-none fixed inset-0 overflow-hidden z-0">
        <div className="absolute -top-40 left-1/5 w-[560px] h-[560px] bg-[#2979FF]/16 rounded-full blur-3xl" />
        <div className="absolute top-1/3 right-1/6 w-[480px] h-[480px] bg-[#00F5FF]/10 rounded-full blur-3xl" />
        <div className="absolute bottom-0 left-1/3 w-[480px] h-[480px] bg-[#A855F7]/10 rounded-full blur-3xl" />
      </div>

      {/* 1. LandingNav */}
      <LandingNav />

      {/* 2. Full-Screen Immersive 3D Hero */}
      <section className="relative z-10 pt-14 pb-20 lg:pt-20 lg:pb-28">
        <div className="container-app grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 text-center lg:text-left">
            <div className="inline-flex items-center gap-2 bg-[#141B2D]/85 border border-[#00F5FF]/30 rounded-full px-4 py-1.5 mb-6 shadow-lg shadow-[#2979FF]/15">
              <Star className="h-3.5 w-3.5 text-[#00F5FF] fill-[#00F5FF]" />
              <span className="text-xs font-medium text-[#A5AEC4] tracking-wide">
                Next-Gen AI Website Builder · SEO &amp; GEO Ready
              </span>
            </div>

            <h1 className="font-heading text-4xl sm:text-5xl lg:text-6xl font-bold text-[#F5F7FF] mb-6 leading-[1.08] tracking-tight text-balance">
              Forge Your Business Website{' '}
              <span className="gradient-text">in Minutes with AI</span>
            </h1>

            <p className="text-base sm:text-lg text-[#A5AEC4] max-w-2xl mx-auto lg:mx-0 mb-8 leading-relaxed">
              Describe your business once. WebsiteForge plans your sitemap, composes semantic
              multi-page HTML &amp; JSON-LD, audits 8 SEO + 6 GEO rules, and exports a clean
              static ZIP bundle.
            </p>

            <div className="flex flex-col sm:flex-row items-center justify-center lg:justify-start gap-4 mb-10">
              <Link
                href="/register"
                className="btn-primary text-base px-8 py-3.5 flex items-center gap-2 group neon-glow"
              >
                Start Building Free
                <ArrowRight className="h-4 w-4 group-hover:translate-x-1 transition-transform" />
              </Link>
              <Link href="/login" className="btn-secondary text-base px-8 py-3.5">
                Sign In to Workspace
              </Link>
            </div>

            <div className="flex flex-wrap justify-center lg:justify-start gap-2.5">
              {[
                'AI Brief Analysis',
                '5-Page Sitemap',
                '8 SEO Rules',
                '6 GEO Rules',
                'Version Diff & Restore',
                '1-Click ZIP Export',
              ].map((pill) => (
                <span
                  key={pill}
                  className="text-xs font-medium text-[#A5AEC4] bg-[#141B2D]/75 border border-white/10 rounded-full px-3.5 py-1.5 backdrop-blur-md"
                >
                  <span className="text-[#39FF88] mr-1.5">✓</span>
                  {pill}
                </span>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="relative rounded-3xl glass-panel neon-border p-3 neon-glow">
              <Hero3DScene />
              <div className="px-4 pb-3 flex items-center justify-between text-[11px] font-mono text-[#A5AEC4]">
                <span className="flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-[#39FF88] animate-pulse" />
                  Holographic Composition Engine
                </span>
                <span className="text-[#00F5FF]">WebGL / 60fps</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Neon Feature Cards with 3D TiltCard */}
      <section id="features" className="relative z-10 py-20 bg-[#101526]/55 border-y border-white/10">
        <div className="container-app">
          <div className="text-center mb-14">
            <Badge variant="info" className="mb-3">
              Platform Capabilities
            </Badge>
            <h2 className="font-heading text-3xl md:text-4xl font-bold text-[#F5F7FF] mb-4">
              Built for Modern Search &amp; AI Discovery
            </h2>
            <p className="text-base sm:text-lg text-[#A5AEC4] max-w-xl mx-auto leading-relaxed">
              Every module works together from business intake to audited static export.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[
              {
                icon: Brain,
                accent: 'bg-[#2979FF]/20 border-[#2979FF]/40 text-[#00F5FF]',
                title: 'AI Brief Analysis',
                desc: 'Extract a 7-field business profile from natural language or structured input with automated gap-detection follow-up questions.',
              },
              {
                icon: Map,
                accent: 'bg-[#A855F7]/20 border-[#A855F7]/40 text-[#FF3CAC]',
                title: 'Smart Content Planning',
                desc: 'Generate tailored sitemaps with section outlines, target keywords, primary customer questions, and FAQ items.',
              },
              {
                icon: Code2,
                accent: 'bg-[#00F5FF]/15 border-[#00F5FF]/40 text-[#00F5FF]',
                title: 'Semantic Website Generation',
                desc: 'Produce responsive HTML5 pages with single H1 structure, sanitized inputs, and embedded JSON-LD schema.',
              },
              {
                icon: Search,
                accent: 'bg-[#39FF88]/15 border-[#39FF88]/35 text-[#39FF88]',
                title: 'Deterministic SEO Audit',
                desc: 'Run 8 weighted SEO checks (title, meta description, headings, alt text, schema, links, viewport) with safe one-click patches.',
              },
              {
                icon: Globe,
                accent: 'bg-[#A855F7]/20 border-[#A855F7]/40 text-[#A855F7]',
                title: 'GEO Optimization',
                desc: 'Evaluate answer-first formatting, entity clarity, NAP consistency, FAQ coverage, source cues, and semantic structure.',
              },
              {
                icon: Archive,
                accent: 'bg-[#2979FF]/20 border-[#2979FF]/40 text-[#2979FF]',
                title: 'Version Control & ZIP Export',
                desc: 'Edit copy or metadata live, compare unified HTML diffs, restore previous snapshots, and export offline-ready ZIP bundles.',
              },
            ].map((feature) => (
              <TiltCard key={feature.title} className="p-6">
                <div
                  className={cn(
                    'w-11 h-11 rounded-xl border flex items-center justify-center mb-4',
                    feature.accent
                  )}
                >
                  <feature.icon className="h-5 w-5" />
                </div>
                <h3 className="font-heading text-lg font-semibold text-[#F5F7FF] mb-2">
                  {feature.title}
                </h3>
                <p className="text-sm text-[#A5AEC4] leading-relaxed">{feature.desc}</p>
              </TiltCard>
            ))}
          </div>
        </div>
      </section>

      {/* 4. Interactive How-It-Works Section */}
      <section id="how-it-works" className="relative z-10 py-20">
        <div className="container-app">
          <div className="text-center mb-12">
            <Badge variant="purple" className="mb-3">
              3-Stage Pipeline
            </Badge>
            <h2 className="font-heading text-3xl md:text-4xl font-bold text-[#F5F7FF] mb-4">
              How WebsiteForge Works
            </h2>
            <p className="text-base text-[#A5AEC4] max-w-xl mx-auto">
              Click any stage to inspect what happens under the hood.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            {[
              {
                step: '01',
                title: 'Describe Your Business',
                summary: 'Structured 7-field form or freeform natural language.',
                detail:
                  'Prompt-delimited Gemini extraction builds a validated BusinessBriefSchema and flags missing context before planning begins.',
              },
              {
                step: '02',
                title: 'Generate & Customize',
                summary: 'Content plan, multi-page HTML/CSS & live split editor.',
                detail:
                  'Review the generated 5-page sitemap, launch background composition, and refine copy or metadata with desktop/tablet/mobile preview.',
              },
              {
                step: '03',
                title: 'Audit, Approve & Export',
                summary: 'Weighted SEO/GEO compliance + versioned auto-fixes.',
                detail:
                  'Approve deterministic HTML patches (creating traceable PageVersion snapshots), publish your project, and download a static ZIP.',
              },
            ].map((item, idx) => {
              const selected = activeStep === idx;
              return (
                <button
                  key={item.step}
                  type="button"
                  onClick={() => setActiveStep(idx)}
                  className={cn(
                    'text-left p-6 rounded-2xl border transition-all duration-200',
                    selected
                      ? 'bg-[#141B2D]/90 border-[#00F5FF]/60 shadow-lg shadow-[#2979FF]/20'
                      : 'bg-[#101526]/70 border-white/10 hover:border-white/25'
                  )}
                >
                  <div className="flex items-center justify-between mb-4">
                    <span className="inline-flex items-center justify-center w-11 h-11 rounded-xl bg-gradient-to-br from-[#2979FF] to-[#00F5FF] font-mono text-sm font-bold text-[#F5F7FF]">
                      {item.step}
                    </span>
                    <span className="font-mono text-[11px] text-[#00F5FF]">
                      {selected ? 'ACTIVE STAGE' : 'SELECT'}
                    </span>
                  </div>
                  <h3 className="font-heading text-lg font-semibold text-[#F5F7FF] mb-2">
                    {item.title}
                  </h3>
                  <p className="text-sm text-[#A5AEC4] mb-3">{item.summary}</p>
                  {selected && (
                    <p className="text-xs text-[#F5F7FF]/90 bg-[#080B14]/70 border border-white/10 rounded-lg p-3 leading-relaxed animate-fade-in">
                      {item.detail}
                    </p>
                  )}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5. Interactive Website Functionality Preview */}
      <section className="relative z-10 py-20 bg-[#101526]/50 border-y border-white/10">
        <div className="container-app">
          <div className="text-center mb-10">
            <h2 className="font-heading text-3xl md:text-4xl font-bold text-[#F5F7FF] mb-3">
              Interactive Studio Showcase
            </h2>
            <p className="text-sm sm:text-base text-[#A5AEC4] max-w-xl mx-auto">
              Switch tabs to preview the end-to-end engineering workflow.
            </p>
          </div>

          <div className="max-w-4xl mx-auto glass-panel rounded-2xl overflow-hidden neon-border">
            <div className="flex flex-wrap border-b border-white/10 bg-[#080B14]/75 p-2 gap-2">
              {SHOWCASE_TABS.map((tab) => {
                const active = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveTab(tab.id)}
                    className={cn(
                      'px-4 py-2 rounded-lg text-xs sm:text-sm font-medium transition-all',
                      active
                        ? 'bg-gradient-to-r from-[#2979FF] to-[#00F5FF] text-[#F5F7FF] shadow-md'
                        : 'text-[#A5AEC4] hover:text-[#F5F7FF] hover:bg-white/5'
                    )}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            <div className="p-6 sm:p-8 grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
              <div className="space-y-3">
                <Badge variant="info">{selectedShowcase.badge}</Badge>
                <h3 className="font-heading text-xl font-bold text-[#F5F7FF]">
                  {selectedShowcase.title}
                </h3>
                <p className="text-sm text-[#A5AEC4] leading-relaxed">
                  {selectedShowcase.desc}
                </p>
                <Link href="/register" className="inline-flex items-center gap-1.5 text-sm text-[#00F5FF] hover:underline pt-1">
                  Try it in your workspace <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              <div className="rounded-xl bg-[#080B14] border border-white/10 p-4 font-mono text-xs space-y-2 shadow-inner">
                <div className="flex items-center gap-1.5 pb-2 border-b border-white/10">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#EF4444]/80" />
                  <span className="w-2.5 h-2.5 rounded-full bg-[#F59E0B]/80" />
                  <span className="w-2.5 h-2.5 rounded-full bg-[#39FF88]/80" />
                  <span className="ml-2 text-[10px] text-[#A5AEC4]">websiteforge-engine</span>
                </div>
                {selectedShowcase.previewLines.map((line, i) => (
                  <div key={i} className="text-[#00F5FF]/90 leading-relaxed">
                    <span className="text-[#A855F7] mr-2">&gt;</span>
                    {line}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Animated Statistics Section */}
      <section id="stats" className="relative z-10 py-16 border-b border-white/10">
        <div className="container-app">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-8 text-center">
            {[
              { value: 5, suffix: ' Pages', label: 'Generated Per Site' },
              { value: 8, suffix: '', label: 'SEO Audit Rules' },
              { value: 6, suffix: '', label: 'GEO Audit Rules' },
              { value: 100, suffix: '%', label: 'Static ZIP Portability' },
            ].map((stat) => (
              <div key={stat.label} className="p-4 rounded-2xl glass-panel">
                <div className="font-mono text-3xl sm:text-4xl font-bold gradient-text mb-2">
                  <AnimatedCounter value={stat.value} suffix={stat.suffix} duration={800} />
                </div>
                <div className="text-[#A5AEC4] text-xs sm:text-sm font-medium">{stat.label}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 7. Benefits & Use Cases */}
      <section className="relative z-10 py-20 bg-[#101526]/40">
        <div className="container-app">
          <div className="text-center mb-12">
            <h2 className="font-heading text-3xl md:text-4xl font-bold text-[#F5F7FF] mb-3">
              Tailored for Every Local &amp; Digital Business
            </h2>
            <p className="text-sm sm:text-base text-[#A5AEC4] max-w-xl mx-auto">
              Pre-validated evaluation niches and agile startup templates.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {[
              {
                icon: Store,
                title: 'Artisan Bakeries',
                desc: 'Showcase daily menus, custom cake inquiries, hours, and local neighborhood schema.',
              },
              {
                icon: Stethoscope,
                title: 'Clinics & Practices',
                desc: 'Highlight treatments, practitioner credentials, patient FAQs, and appointment CTAs.',
              },
              {
                icon: GraduationCap,
                title: 'Tutoring Academies',
                desc: 'Present curriculum tracks, exam prep programs, schedules, and parent Q&A sections.',
              },
              {
                icon: Rocket,
                title: 'Digital Startups',
                desc: 'Launch clean product positioning, service tiers, and AI-readable documentation fast.',
              },
            ].map((uc) => (
              <TiltCard key={uc.title} className="p-5">
                <div className="w-10 h-10 rounded-xl bg-[#2979FF]/15 border border-[#2979FF]/35 flex items-center justify-center mb-3 text-[#00F5FF]">
                  <uc.icon className="h-5 w-5" />
                </div>
                <h3 className="font-heading text-base font-semibold text-[#F5F7FF] mb-1.5">
                  {uc.title}
                </h3>
                <p className="text-xs text-[#A5AEC4] leading-relaxed">{uc.desc}</p>
              </TiltCard>
            ))}
          </div>
        </div>
      </section>

      {/* 8. Workflow & Sample Evaluation Highlights (honest benchmarks) */}
      <section className="relative z-10 py-20 border-t border-white/10">
        <div className="container-app">
          <div className="max-w-4xl mx-auto glass-panel rounded-2xl p-8 md:p-10">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-6">
              <div>
                <Badge variant="success" className="mb-2">
                  Transparent Engineering
                </Badge>
                <h2 className="font-heading text-2xl sm:text-3xl font-bold text-[#F5F7FF]">
                  Deterministic Scoring, Zero Guesswork
                </h2>
              </div>
              <ShieldCheck className="h-10 w-10 text-[#39FF88] flex-shrink-0" />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
              <div className="p-4 rounded-xl bg-[#080B14]/70 border border-white/10">
                <p className="font-mono text-xs text-[#00F5FF] mb-1">WEIGHTED FORMULA</p>
                <p className="font-heading font-semibold text-[#F5F7FF] mb-1">
                  100 × Σ(wᵢ · passᵢ) / Σ(wᵢ)
                </p>
                <p className="text-xs text-[#A5AEC4]">
                  High=3, Medium=2, Low=1 weights make every point explainable.
                </p>
              </div>
              <div className="p-4 rounded-xl bg-[#080B14]/70 border border-white/10">
                <p className="font-mono text-xs text-[#A855F7] mb-1">VERSION SNAPSHOTS</p>
                <p className="font-heading font-semibold text-[#F5F7FF] mb-1">
                  Full Diff &amp; Restore
                </p>
                <p className="text-xs text-[#A5AEC4]">
                  Every manual edit or approved fix snapshots the previous version automatically.
                </p>
              </div>
              <div className="p-4 rounded-xl bg-[#080B14]/70 border border-white/10">
                <p className="font-mono text-xs text-[#39FF88] mb-1">HONEST AI LABELS</p>
                <p className="font-heading font-semibold text-[#F5F7FF] mb-1">
                  Advisory GEO Cues
                </p>
                <p className="text-xs text-[#A5AEC4]">
                  AI-assisted rules are clearly tagged as suggestions, never ranking guarantees.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 9. Interactive FAQ Accordion */}
      <section className="relative z-10 py-20 bg-[#101526]/45 border-t border-white/10">
        <div className="container-app max-w-3xl">
          <div className="text-center mb-10">
            <h2 className="font-heading text-3xl font-bold text-[#F5F7FF] mb-3">
              Frequently Asked Questions
            </h2>
          </div>
          <div className="space-y-3">
            {FAQ_ITEMS.map((item, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={item.q}
                  className="rounded-xl bg-[#141B2D]/75 border border-white/10 overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setOpenFaq(isOpen ? null : idx)}
                    className="w-full flex items-center justify-between gap-4 px-5 py-4 text-left hover:bg-white/5 transition-colors"
                  >
                    <span className="font-heading text-sm sm:text-base font-semibold text-[#F5F7FF]">
                      {item.q}
                    </span>
                    <ChevronDown
                      className={cn(
                        'h-4 w-4 text-[#00F5FF] flex-shrink-0 transition-transform duration-200',
                        isOpen && 'rotate-180'
                      )}
                    />
                  </button>
                  {isOpen && (
                    <div className="px-5 pb-4 text-sm text-[#A5AEC4] leading-relaxed border-t border-white/10 pt-3 animate-fade-in">
                      {item.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Final CTA */}
      <section className="relative z-10 py-20">
        <div className="container-app text-center">
          <div className="max-w-2xl mx-auto glass-panel neon-border rounded-3xl p-10 md:p-14 neon-glow">
            <div className="flex justify-center mb-6">
              <div className="w-14 h-14 bg-gradient-to-br from-[#2979FF] via-[#00F5FF] to-[#A855F7] rounded-2xl flex items-center justify-center shadow-lg shadow-[#2979FF]/30">
                <Sparkles className="h-7 w-7 text-[#F5F7FF]" />
              </div>
            </div>
            <h2 className="font-heading text-3xl md:text-4xl font-bold text-[#F5F7FF] mb-4">
              Ready to Launch Your Site?
            </h2>
            <p className="text-base text-[#A5AEC4] mb-8 leading-relaxed">
              Create your workspace and generate your first AI-optimized business website today.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <Link
                href="/register"
                className="btn-primary text-base px-8 py-3.5 flex items-center gap-2 group"
              >
                Get Started Free
                <ArrowRight className="h-4 w-4 group-hover:translate-x-1 transition-transform" />
              </Link>
              <div className="flex items-center gap-2 text-sm text-[#A5AEC4]">
                <CheckCircle2 className="h-4 w-4 text-[#39FF88]" />
                Free workspace access
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 10. Futuristic Footer */}
      <footer className="relative z-10 bg-[var(--bg-secondary)] border-t border-[var(--border-subtle)] text-[var(--text-secondary)] py-12">
        <div className="container-app">
          <div className="flex flex-col md:flex-row items-center justify-between gap-6">
            <div className="flex items-center gap-2.5">
              <div className="w-7 h-7 bg-gradient-to-br from-[var(--accent-primary)] to-[var(--accent-secondary)] rounded-lg flex items-center justify-center">
                <Zap className="h-3.5 w-3.5 text-white" />
              </div>
              <span className="font-heading font-bold text-[var(--text-main)] text-sm">{BRANDING.name}</span>
            </div>

            <div className="flex flex-wrap items-center justify-center gap-6 text-sm">
              <a href="#features" className="hover:text-[var(--accent-primary)] transition-colors">
                Features
              </a>
              <a href="#how-it-works" className="hover:text-[var(--accent-primary)] transition-colors">
                How it Works
              </a>
              <Link href="/login" className="hover:text-[var(--accent-primary)] transition-colors">
                Sign In
              </Link>
              <Link href="/register" className="hover:text-[var(--accent-primary)] transition-colors">
                Register
              </Link>
            </div>

            <p className="text-xs text-[var(--text-secondary)]">{BRANDING.copyright}</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
