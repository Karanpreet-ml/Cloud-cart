import React, { useState } from 'react'
import {
  DownloadCloud,
  Globe,
  Loader2,
  Sparkles,
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  Layers,
  ArrowRight,
  Info,
  X,
} from 'lucide-react'
import { Card } from '../ui/Card'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { Input } from '../ui/Input'
import { useToast } from '../toaster/Toaster'
import { importsApi } from '../../api/baseApi'
import { ScrapeUrlResponse } from '../../types'

interface ScrapeUrlBarProps {
  onScrapeSuccess: (response: ScrapeUrlResponse) => void
  userRole?: 'ADMIN' | 'MERCHANT' | string
  saveToDb?: boolean
}

export const ScrapeUrlBar: React.FC<ScrapeUrlBarProps> = ({
  onScrapeSuccess,
  userRole = 'ADMIN',
  saveToDb = false,
}) => {
  const { showToast } = useToast()
  const [url, setUrl] = useState('')
  const [scraping, setScraping] = useState(false)
  const [lastResult, setLastResult] = useState<ScrapeUrlResponse | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  // Preset example URLs for quick testing
  const presets = [
    {
      label: 'Amazon Laptops',
      platform: 'AMAZON',
      url: 'https://www.amazon.in/s?k=macbook+air',
    },
    {
      label: 'Amazon Headphones',
      platform: 'AMAZON',
      url: 'https://www.amazon.in/s?k=sony+headphones',
    },
    {
      label: 'Flipkart Mobiles',
      platform: 'FLIPKART',
      url: 'https://www.flipkart.com/search?q=smartphones',
    },
    {
      label: 'Flipkart Smartwatches',
      platform: 'FLIPKART',
      url: 'https://www.flipkart.com/search?q=smartwatch',
    },
  ]

  const normalizeScraperInput = (raw: string): string => {
    const firstLine =
      raw
        .split(/\r?\n/)
        .map((l) => l.trim())
        .find((l) => l.length > 0) || ''
    if (!firstLine) return ''
    if (/^https?:\/\//i.test(firstLine)) return firstLine
    // Keep dangerous / non-http explicit schemes rejected by validator
    if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(firstLine)) return firstLine
    const lower = firstLine.toLowerCase()
    if (lower.includes('amazon.') || lower.includes('flipkart.com')) {
      return `https://${firstLine.replace(/^\/+/, '')}`
    }
    // Plain search phrase (e.g., "mens trousers" or "chelsea boots") without domain
    if (!firstLine.includes('.') && !firstLine.includes('/')) {
      return `https://www.amazon.in/s?k=${encodeURIComponent(firstLine)}`
    }
    return `https://${firstLine}`
  }

  const handleScrape = async (e?: React.FormEvent) => {
    if (e) e.preventDefault()
    const rawTrimmed = url.trim()

    if (!rawTrimmed) {
      showToast('Please enter an Amazon or Flipkart URL (or search phrase) to scrape.', 'warning')
      return
    }

    const trimmed = normalizeScraperInput(rawTrimmed)
    if (trimmed !== url) setUrl(trimmed)

    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      showToast('Please provide a valid HTTP/HTTPS marketplace URL.', 'error')
      return
    }

    const lower = trimmed.toLowerCase()
    if (!lower.includes('amazon.') && !lower.includes('flipkart.com')) {
      showToast('Only Amazon and Flipkart listing URLs (or search terms) are supported.', 'error')
      return
    }

    try {
      setScraping(true)
      setErrorMessage(null)
      setLastResult(null)

      const result = await importsApi.scrapeProducts({
        url: trimmed,
        max_pages: 1,
        save_to_db: saveToDb,
      })

      setLastResult(result)
      showToast(result.message || 'Products scraped and imported successfully!', 'success')
      onScrapeSuccess(result)
    } catch (err: any) {
      const msg =
        err.response?.data?.detail ||
        err.response?.data?.message ||
        err.message ||
        'Failed to scrape target URL. Please ensure the page is accessible.'
      setErrorMessage(msg)
      showToast(msg, 'error')
    } finally {
      setScraping(false)
    }
  }

  return (
    <Card className="p-5 border-slate-200 dark:border-slate-800 bg-gradient-to-r from-slate-50 via-white to-slate-50 dark:from-slate-900/90 dark:via-slate-900 dark:to-slate-900/90 shadow-sm">
      <div className="space-y-4">
        {/* Header Section */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 dark:border-slate-800/80 pb-3">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-red-100 dark:bg-red-950/60 text-[#EF233C] flex items-center justify-center font-bold shrink-0">
              <DownloadCloud size={18} />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="text-sm font-black text-slate-900 dark:text-white">
                  Live Product Scraper
                </h3>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
                  {userRole === 'ADMIN' ? 'Admin Exclusive' : 'Seller Tool'}
                </span>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Paste any Amazon or Flipkart category / search URL to extract live listings with duplicate protection.
              </p>
            </div>
          </div>

          {/* Supported Marketplace Badges */}
          <div className="flex items-center gap-2 self-start sm:self-auto">
            <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2.5 py-1 rounded-md bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20">
              <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" />
              Amazon.in / .com
            </span>
            <span className="inline-flex items-center gap-1 text-[11px] font-bold px-2.5 py-1 rounded-md bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
              <span className="w-1.5 h-1.5 rounded-full bg-blue-500 animate-pulse" />
              Flipkart.com
            </span>
          </div>
        </div>

        {/* Input Bar & Submit Form */}
        <form onSubmit={handleScrape} className="flex flex-col sm:flex-row gap-2.5 items-stretch">
          <div className="relative flex-1">
            <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
              <Globe size={16} />
            </div>
            <input
              type="text"
              inputMode="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="Paste any Amazon / Flipkart URL or search term (e.g., flipkart.com/q/pants)..."
              disabled={scraping}
              className="w-full pl-10 pr-10 py-2.5 text-xs font-mono rounded-xl bg-white dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-slate-900 dark:text-white placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-[#EF233C]/20 focus:border-[#EF233C] transition-all disabled:opacity-60"
            />
            {url && (
              <button
                type="button"
                onClick={() => setUrl('')}
                disabled={scraping}
                className="absolute inset-y-0 right-0 pr-3 flex items-center text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
              >
                <X size={14} />
              </button>
            )}
          </div>

          <Button
            type="submit"
            size="md"
            disabled={scraping || !url.trim()}
            isLoading={scraping}
            className="sm:w-auto shrink-0 shadow-sm"
          >
            {scraping ? (
              'Scraping DOM...'
            ) : (
              <span className="inline-flex items-center gap-1.5">
                <DownloadCloud size={16} />
                Scrape Products
              </span>
            )}
          </Button>
        </form>

        {/* Quick presets */}
        <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
          <span className="text-[11px] font-semibold text-slate-400">Quick Test URLs:</span>
          {presets.map((preset) => (
            <button
              key={preset.label}
              type="button"
              disabled={scraping}
              onClick={() => {
                setUrl(preset.url)
              }}
              className="text-[11px] px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200/80 dark:bg-slate-800/60 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium transition-colors border border-slate-200/60 dark:border-slate-700/60 flex items-center gap-1"
            >
              <span>{preset.label}</span>
              <span
                className={`text-[9px] px-1 py-0.2 rounded font-bold ${
                  preset.platform === 'AMAZON'
                    ? 'bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                    : 'bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                }`}
              >
                {preset.platform}
              </span>
            </button>
          ))}
        </div>

        {/* Scraping in progress feedback */}
        {scraping && (
          <div className="p-3.5 rounded-xl bg-blue-50/70 dark:bg-blue-950/30 border border-blue-200/80 dark:border-blue-900/60 flex items-center gap-3 animate-pulse">
            <Loader2 size={18} className="animate-spin text-blue-600 dark:text-blue-400 shrink-0" />
            <div className="text-xs text-blue-800 dark:text-blue-200 space-y-0.5">
              <div className="font-bold">Playwright Engine Active</div>
              <div className="text-[11px] text-blue-600 dark:text-blue-400">
                Opening Chromium browser context, rendering JavaScript DOM, and parsing product cards with BeautifulSoup...
              </div>
            </div>
          </div>
        )}

        {/* Last Scrape Result Notification */}
        {lastResult && !scraping && (
          <div className="p-3.5 rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs">
            <div className="flex items-start gap-2.5">
              <CheckCircle2 size={18} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <div className="font-bold text-emerald-950 dark:text-emerald-100">
                  {lastResult.message}
                </div>
                <div className="text-[11px] text-emerald-700 dark:text-emerald-300 mt-0.5 flex flex-wrap gap-x-3 gap-y-1">
                  <span>Batch: <code className="font-mono">{lastResult.batch_id}</code></span>
                  <span>Extracted: <strong>{lastResult.total_extracted}</strong></span>
                  <span>New: <strong>{lastResult.imported_count}</strong></span>
                  <span>Duplicates Flagged: <strong>{lastResult.flagged_count}</strong></span>
                  <span>Skipped: <strong>{lastResult.skipped_count}</strong></span>
                </div>
              </div>
            </div>
            <button
              onClick={() => setLastResult(null)}
              className="text-emerald-600 hover:text-emerald-800 dark:text-emerald-400 dark:hover:text-emerald-200 self-end sm:self-auto p-1"
            >
              <X size={14} />
            </button>
          </div>
        )}

        {/* Error message */}
        {errorMessage && !scraping && (
          <div className="p-3.5 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-800/60 flex items-start justify-between gap-3 text-xs">
            <div className="flex items-start gap-2.5">
              <AlertCircle size={18} className="text-red-600 dark:text-red-400 shrink-0 mt-0.5" />
              <div>
                <div className="font-bold text-red-950 dark:text-red-100">Extraction Error</div>
                <div className="text-[11px] text-red-700 dark:text-red-300 mt-0.5">{errorMessage}</div>
              </div>
            </div>
            <button
              onClick={() => setErrorMessage(null)}
              className="text-red-600 hover:text-red-800 dark:text-red-400 dark:hover:text-red-200 p-1"
            >
              <X size={14} />
            </button>
          </div>
        )}
      </div>
    </Card>
  )
}
