import React, { useState, useEffect } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Globe,
  CheckCircle2,
  ArrowRight,
  DownloadCloud,
  X,
  Store,
} from 'lucide-react'
import { Card } from '../../../components/ui/Card'
import { Button } from '../../../components/ui/Button'
import { useToast } from '../../../components/toaster/Toaster'
import { importsApi } from '../../../api/baseApi'
import { ScrapedItemPreview, ScrapeUrlResponse } from '../../../types'
import { ScrapeUrlBar } from '../../../components/imports/ScrapeUrlBar'
import { ScrapedPreviewGrid } from '../../../components/imports/ScrapedPreviewGrid'
import { PATHS } from '../../../routes/routes'

const SCRAPED_SESSION_KEY = 'cloudcart_current_scraped_items'

export const AdminImportsPage: React.FC = () => {
  const { showToast } = useToast()
  const navigate = useNavigate()

  const [scrapedProducts, setScrapedProducts] = useState<ScrapedItemPreview[]>(() => {
    try {
      const saved = sessionStorage.getItem(SCRAPED_SESSION_KEY)
      return saved ? JSON.parse(saved) : []
    } catch {
      return []
    }
  })

  const [platform, setPlatform] = useState<string>('AMAZON')
  const [savingAll, setSavingAll] = useState(false)
  const [saveSuccessInfo, setSaveSuccessInfo] = useState<{
    count: number
    batchId?: string
    publishLive?: boolean
  } | null>(null)

  useEffect(() => {
    try {
      if (scrapedProducts.length > 0) {
        sessionStorage.setItem(SCRAPED_SESSION_KEY, JSON.stringify(scrapedProducts))
      } else {
        sessionStorage.removeItem(SCRAPED_SESSION_KEY)
      }
    } catch {
      // ignore
    }
  }, [scrapedProducts])

  const handleScrapeSuccess = (response: ScrapeUrlResponse) => {
    setSaveSuccessInfo(null)
    const items = response.scraped_items || []
    if (items.length > 0) {
      setScrapedProducts(items)
      setPlatform(response.source_platform || 'AMAZON')
      showToast(
        `Extracted ${items.length} genuine products! Select items below to Save or Publish Live to the store.`,
        'success'
      )
    } else if (response.products && response.products.length > 0) {
      const mapped: ScrapedItemPreview[] = response.products.map((p) => ({
        source_platform: p.source_platform || 'AMAZON',
        source_id: p.source_id || String(p.id),
        source_url: p.source_url || '',
        title: p.name,
        name: p.name,
        description: p.description,
        price: Number(p.price) || 0,
        original_price: p.original_price ? Number(p.original_price) : undefined,
        brand: p.brand,
        image_url: p.image_url,
        rating: p.rating ? Number(p.rating) : 4.5,
        reviews_count: p.reviews_count || 0,
      }))
      setScrapedProducts(mapped)
      setPlatform(response.source_platform || 'AMAZON')
    }
  }

  const handleClearAll = () => {
    setScrapedProducts([])
    setSaveSuccessInfo(null)
    try {
      sessionStorage.removeItem(SCRAPED_SESSION_KEY)
    } catch {
      // ignore
    }
    showToast('Cleared all currently displayed scraped products from this page.', 'info')
  }

  const handleRemoveItem = (indexToRemove: number) => {
    setScrapedProducts((prev) => prev.filter((_, idx) => idx !== indexToRemove))
    showToast('Removed item from preview.', 'info')
  }

  const persistScrapedSelection = async (
    selectedItems: ScrapedItemPreview[],
    selectedIndices: number[],
    publishLive: boolean
  ) => {
    if (selectedItems.length === 0) return

    const res = await importsApi.saveScrapedItems({
      items: selectedItems,
      source_platform: platform,
      publish_live: publishLive,
    })

    const savedCount = (res.imported_count || 0) + (res.flagged_count || 0)
    const skippedCount = res.skipped_count || 0
    const failedCount = res.failed_count || 0

    if (savedCount === 0 && skippedCount === 0 && failedCount > 0) {
      showToast(`Failed to ${publishLive ? 'publish' : 'save'} ${failedCount} item(s).`, 'error')
      return
    }

    setSaveSuccessInfo({ count: savedCount, batchId: res.batch_id, publishLive })

    if (savedCount === 0 && skippedCount > 0) {
      showToast(
        `All ${skippedCount} selected item(s) are already live or present in the database.`,
        'info'
      )
    } else if (publishLive) {
      const extra = skippedCount > 0 ? ` (${skippedCount} already live skipped)` : ''
      showToast(
        `Published ${savedCount} product(s) live to the customer store${extra}!`,
        'success'
      )
    } else {
      const extra = skippedCount > 0 ? ` (${skippedCount} duplicates skipped)` : ''
      showToast(
        `Saved ${savedCount} product(s) privately to Saved Scraped Products${extra}.`,
        'success'
      )
    }

    const indexSet = new Set(selectedIndices)
    setScrapedProducts((prev) => prev.filter((_, idx) => !indexSet.has(idx)))
  }

  const handleSaveItems = async (
    selectedItems: ScrapedItemPreview[],
    selectedIndices: number[],
    publishLive: boolean
  ) => {
    try {
      await persistScrapedSelection(selectedItems, selectedIndices, publishLive)
    } catch (err: any) {
      const msg =
        err.response?.data?.detail ||
        (err.code === 'ECONNABORTED'
          ? 'Request timed out. Please try again.'
          : err.message) ||
        `Failed to ${publishLive ? 'publish' : 'save'} selected products`
      showToast(msg, 'error')
    }
  }

  const handleSaveAll = async () => {
    if (scrapedProducts.length === 0) return
    try {
      setSavingAll(true)
      const allIndices = scrapedProducts.map((_, idx) => idx)
      await persistScrapedSelection(scrapedProducts, allIndices, false)
    } catch (err: any) {
      const msg =
        err.response?.data?.detail ||
        (err.code === 'ECONNABORTED'
          ? 'Saving took too long and timed out. Please try again.'
          : err.message) ||
        'Failed to save scraped products to database'
      showToast(msg, 'error')
    } finally {
      setSavingAll(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* 1. Header with Title & Quick Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-red-100 dark:bg-red-950/60 text-[#EF233C] flex items-center justify-center font-bold">
              <Globe size={18} />
            </div>
            <h1 className="text-2xl font-black text-slate-900 dark:text-white">
              Product Scraper
            </h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Scrape genuine marketplace products, select items manually, and choose to Save as draft or Publish Live to the customer store.
          </p>
        </div>

        <Link to={PATHS.ADMIN.SAVED_IMPORTS}>
          <Button
            variant="outline"
            size="sm"
            className="self-start sm:self-auto flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-200 hover:text-[#EF233C]"
          >
            <DownloadCloud size={14} className="text-[#EF233C]" />
            Saved Scraped Products Page
            <ArrowRight size={13} />
          </Button>
        </Link>
      </div>

      {/* 2. Scraper Input Bar (Amazon & Flipkart) */}
      <ScrapeUrlBar
        onScrapeSuccess={handleScrapeSuccess}
        userRole="ADMIN"
        saveToDb={false}
      />

      {/* 3. Save / Publish Confirmation Banner */}
      {saveSuccessInfo && (
        <Card className="p-4 bg-emerald-50/80 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs shadow-xs animate-in fade-in-50 duration-200">
          <div className="flex items-start gap-2.5">
            <CheckCircle2 size={18} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold text-emerald-950 dark:text-emerald-100 text-sm">
                {saveSuccessInfo.publishLive
                  ? `${saveSuccessInfo.count} Product(s) Published Live to Customer Store!`
                  : `${saveSuccessInfo.count} Product(s) Saved to Database Successfully!`}
              </div>
              <div className="text-emerald-800 dark:text-emerald-300 text-[11px] mt-0.5">
                {saveSuccessInfo.publishLive
                  ? 'Categorized automatically and published live on the customer storefront.'
                  : 'Stored safely as an unpublished draft and kept hidden from customers until approved.'}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-2 self-end sm:self-auto shrink-0">
            {saveSuccessInfo.publishLive ? (
              <Button
                onClick={() => navigate(PATHS.SHOP)}
                size="sm"
                className="bg-[#EF233C] hover:bg-[#D90429] text-white font-bold text-xs flex items-center gap-1.5"
              >
                <Store size={13} />
                View Live Store
              </Button>
            ) : (
              <Button
                onClick={() => navigate(PATHS.ADMIN.SAVED_IMPORTS)}
                size="sm"
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs flex items-center gap-1.5"
              >
                <DownloadCloud size={13} />
                Open Saved Scraped Products
              </Button>
            )}
            <button
              onClick={() => setSaveSuccessInfo(null)}
              className="text-emerald-600 hover:text-emerald-800 p-1"
            >
              <X size={14} />
            </button>
          </div>
        </Card>
      )}

      {/* 4. Scraped Products Preview Grid */}
      {scrapedProducts.length > 0 ? (
        <ScrapedPreviewGrid
          items={scrapedProducts}
          platform={platform}
          savingAll={savingAll}
          onClearAll={handleClearAll}
          onSaveAll={handleSaveAll}
          onRemoveItem={handleRemoveItem}
          onSaveItems={handleSaveItems}
        />
      ) : (
        <Card className="p-12 text-center bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="w-14 h-14 rounded-full bg-red-50 dark:bg-red-950/40 text-[#EF233C] flex items-center justify-center mx-auto mb-3">
            <Globe size={26} />
          </div>
          <h3 className="text-base font-bold text-slate-900 dark:text-white">
            Ready to Scrape Marketplace Products
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1.5 max-w-md mx-auto leading-relaxed">
            Paste any Amazon or Flipkart product listing, bestseller, or category page URL above and click{' '}
            <strong>Scrape Products</strong>. You can then manually select any product and choose between{' '}
            <strong>Save</strong> (draft) or <strong>Publish Live</strong> to the customer store.
          </p>
          <div className="mt-5 flex items-center justify-center gap-3">
            <Link to={PATHS.ADMIN.SAVED_IMPORTS}>
              <Button
                variant="outline"
                size="sm"
                className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-300"
              >
                <DownloadCloud size={14} className="text-[#EF233C]" />
                View Saved Scraped Products
              </Button>
            </Link>
          </div>
        </Card>
      )}
    </div>
  )
}

export default AdminImportsPage
