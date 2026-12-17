import React, { useMemo, useState, useEffect } from 'react'
import {
  Trash2,
  Save,
  ExternalLink,
  X,
  Check,
  Rocket,
  Loader2,
  CheckSquare,
  Square,
} from 'lucide-react'
import { Card } from '../ui/Card'
import { Button } from '../ui/Button'
import { Badge } from '../ui/Badge'
import { ScrapedItemPreview } from '../../types'
import { formatCurrency } from '../../functionality/formatters'

interface ScrapedPreviewGridProps {
  items: ScrapedItemPreview[]
  platform: string
  savingAll: boolean
  publishingAll?: boolean
  onClearAll: () => void
  onSaveAll: () => void
  onRemoveItem: (index: number) => void
  onSaveItems: (selectedItems: ScrapedItemPreview[], selectedIndices: number[], publishLive: boolean) => Promise<void>
}

export const ScrapedPreviewGrid: React.FC<ScrapedPreviewGridProps> = ({
  items,
  platform,
  savingAll,
  publishingAll = false,
  onClearAll,
  onSaveAll,
  onRemoveItem,
  onSaveItems,
}) => {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set())
  const [busyMode, setBusyMode] = useState<'save_selected' | 'publish_selected' | null>(null)
  const [singleBusy, setSingleBusy] = useState<{ key: string; mode: 'save' | 'publish' } | null>(null)

  const itemKeys = useMemo(() => {
    const seen = new Map<string, number>()
    return items.map((item) => {
      const base = item.source_id
        ? `${item.source_platform || 'AMZ'}:${item.source_id}`
        : `title:${item.title}:${item.price}`
      const occ = seen.get(base) || 0
      seen.set(base, occ + 1)
      return occ === 0 ? base : `${base}#${occ}`
    })
  }, [items])

  // Drop stale selected keys when items are saved, published, or removed
  useEffect(() => {
    const valid = new Set(itemKeys)
    setSelectedKeys((prev) => {
      const next = new Set<string>()
      prev.forEach((k) => {
        if (valid.has(k)) next.add(k)
      })
      return next.size === prev.size ? prev : next
    })
  }, [itemKeys])

  const selectedIndices = useMemo(
    () => itemKeys.map((k, idx) => (selectedKeys.has(k) ? idx : -1)).filter((idx) => idx >= 0),
    [itemKeys, selectedKeys]
  )

  const selectedCount = selectedIndices.length
  const allSelected = items.length > 0 && selectedCount === items.length
  const anyGlobalBusy = savingAll || publishingAll || busyMode !== null

  const toggleSelect = (key: string) => {
    setSelectedKeys((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedKeys(new Set())
    } else {
      setSelectedKeys(new Set(itemKeys))
    }
  }

  const handleBulkSelectedAction = async (publishLive: boolean) => {
    if (selectedIndices.length === 0) return
    const selectedItems = selectedIndices.map((idx) => items[idx]).filter(Boolean)
    setBusyMode(publishLive ? 'publish_selected' : 'save_selected')
    try {
      await onSaveItems(selectedItems, selectedIndices, publishLive)
    } finally {
      setBusyMode(null)
    }
  }

  const handleSingleAction = async (idx: number, key: string, publishLive: boolean) => {
    const item = items[idx]
    if (!item) return
    setSingleBusy({ key, mode: publishLive ? 'publish' : 'save' })
    try {
      await onSaveItems([item], [idx], publishLive)
    } finally {
      setSingleBusy(null)
    }
  }

  return (
    <div className="space-y-4 animate-in fade-in-50 duration-200">
      {/* Top Action Bar */}
      <div className="flex flex-col gap-3 p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 shadow-xs">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-black text-sm text-slate-900 dark:text-white">
              Scraped Products Preview
            </span>
            <Badge
              variant="outline"
              className="text-[11px] font-bold border-red-200 text-red-600 bg-red-50 dark:bg-red-950/40"
            >
              {items.length} items from {platform}
            </Badge>
            <button
              type="button"
              onClick={toggleSelectAll}
              disabled={anyGlobalBusy}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-bold border border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:border-[#EF233C] hover:text-[#EF233C] transition-colors disabled:opacity-50"
            >
              {allSelected ? <CheckSquare size={13} className="text-[#EF233C]" /> : <Square size={13} />}
              {allSelected ? 'Deselect All' : 'Select All'}
            </button>
            <span className="text-[11px] text-slate-400 hidden xl:inline">
              Select products below to Save as draft or Publish live to customer store
            </span>
          </div>

          {/* Primary Batch Buttons */}
          <div className="flex flex-wrap items-center gap-2">
            <Button
              onClick={onClearAll}
              disabled={anyGlobalBusy}
              variant="outline"
              size="sm"
              className="flex items-center gap-1.5 text-xs font-bold text-red-600 hover:bg-red-50 hover:border-red-300 dark:text-red-400 dark:hover:bg-red-950/50"
            >
              <Trash2 size={14} />
              Clear All
            </Button>

            <Button
              onClick={onSaveAll}
              isLoading={savingAll}
              disabled={anyGlobalBusy}
              size="sm"
              className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs flex items-center gap-1.5 shadow-sm"
            >
              <Save size={14} />
              Save All Items ({items.length})
            </Button>
          </div>
        </div>

        {/* Manual Selection Choice Bar (Save vs Publish Live) */}
        {selectedCount > 0 && (
          <div className="pt-3 border-t border-slate-100 dark:border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/80 dark:bg-slate-950/50 -mx-1 px-3 py-2.5 rounded-xl border border-slate-200/70">
            <div className="flex items-center gap-2 text-xs font-bold text-slate-800 dark:text-slate-100">
              <span className="inline-flex items-center justify-center px-2 py-0.5 rounded-full bg-[#EF233C] text-white text-[11px] font-black">
                {selectedCount}
              </span>
              <span>
                {selectedCount === 1 ? '1 product selected' : `${selectedCount} products selected`} — choose an action:
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={anyGlobalBusy}
                isLoading={busyMode === 'save_selected'}
                onClick={() => handleBulkSelectedAction(false)}
                className="text-xs font-bold border-emerald-300 text-emerald-700 hover:bg-emerald-50 dark:border-emerald-800 dark:text-emerald-300 dark:hover:bg-emerald-950/40"
                leftIcon={<Save size={13} />}
              >
                Save Product{selectedCount > 1 ? 's' : ''} ({selectedCount})
              </Button>

              <Button
                type="button"
                size="sm"
                disabled={anyGlobalBusy}
                isLoading={busyMode === 'publish_selected'}
                onClick={() => handleBulkSelectedAction(true)}
                className="bg-[#EF233C] hover:bg-[#D90429] text-white text-xs font-bold shadow-sm shadow-red-500/20"
                leftIcon={<Rocket size={13} />}
              >
                Publish Live to Store ({selectedCount})
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Cards Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
        {items.map((item, idx) => {
          const key = itemKeys[idx]
          const isSelected = selectedKeys.has(key)
          const isThisSingleSaving = singleBusy?.key === key && singleBusy.mode === 'save'
          const isThisSinglePublishing = singleBusy?.key === key && singleBusy.mode === 'publish'
          const cardBusy = anyGlobalBusy || singleBusy?.key === key

          return (
            <Card
              key={key}
              className={`p-4 bg-white dark:bg-slate-900 rounded-xl space-y-3 relative flex flex-col justify-between transition-all ${
                isSelected
                  ? 'border-2 border-[#EF233C] ring-2 ring-red-500/15 shadow-md'
                  : 'border border-slate-200 dark:border-slate-800 hover:shadow-md'
              }`}
            >
              {/* Selection Checkbox (top-left) */}
              <button
                type="button"
                onClick={() => toggleSelect(key)}
                disabled={cardBusy}
                aria-label={isSelected ? `Deselect ${item.title}` : `Select ${item.title}`}
                aria-pressed={isSelected}
                title={isSelected ? 'Selected — click to deselect' : 'Select product'}
                className={`absolute top-2.5 left-2.5 z-10 w-6 h-6 rounded-md border flex items-center justify-center transition-all shadow-2xs ${
                  isSelected
                    ? 'bg-[#EF233C] border-[#EF233C] text-white'
                    : 'bg-white/95 dark:bg-slate-900/95 border-slate-300 dark:border-slate-700 text-transparent hover:border-[#EF233C]'
                }`}
              >
                <Check size={13} strokeWidth={3} />
              </button>

              {/* Discard Button (top-right) */}
              <button
                type="button"
                onClick={() => onRemoveItem(idx)}
                disabled={cardBusy}
                title="Remove from preview"
                className="absolute top-2.5 right-2.5 z-10 w-6 h-6 rounded-full bg-slate-100 hover:bg-red-100 dark:bg-slate-800 dark:hover:bg-red-900/60 text-slate-400 hover:text-red-600 flex items-center justify-center transition-colors disabled:opacity-40"
              >
                <X size={12} />
              </button>

              <div
                className="space-y-3 cursor-pointer"
                onClick={() => !cardBusy && toggleSelect(key)}
              >
                {/* Image Container */}
                <div className="w-full h-44 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-100 dark:border-slate-800 overflow-hidden flex items-center justify-center p-2">
                  <img
                    src={item.image_url || '/placeholder.png'}
                    alt={item.title}
                    className="max-h-full max-w-full object-contain"
                    loading="lazy"
                  />
                </div>

                {/* Badges & ID */}
                <div className="flex items-center justify-between gap-1 text-[10px]">
                  <span
                    className={`font-black px-1.5 py-0.5 rounded ${
                      item.source_platform === 'AMAZON'
                        ? 'bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                        : 'bg-blue-100 dark:bg-blue-950/60 text-blue-700 dark:text-blue-300'
                    }`}
                  >
                    {item.source_platform}
                  </span>
                  <span className="font-mono text-slate-400 truncate max-w-[120px]">
                    {item.source_id}
                  </span>
                </div>

                {/* Title */}
                <h4 className="text-xs font-bold text-slate-900 dark:text-white line-clamp-3 leading-snug">
                  {item.title}
                </h4>
              </div>

              <div className="space-y-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
                {/* Price */}
                <div className="flex items-center gap-2">
                  <span className="text-base font-black text-slate-900 dark:text-white">
                    {formatCurrency(item.price)}
                  </span>
                  {item.original_price && item.original_price > item.price && (
                    <span className="text-xs text-slate-400 line-through">
                      {formatCurrency(item.original_price)}
                    </span>
                  )}
                </div>

                {/* External URL */}
                {item.source_url && (
                  <a
                    href={item.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[11px] text-blue-600 dark:text-blue-400 flex items-center gap-1 hover:underline truncate"
                  >
                    <ExternalLink size={11} />
                    View on {item.source_platform}
                  </a>
                )}

                {/* Per-Card Choice: Save Product vs Publish Live to Customer Store */}
                <div className="grid grid-cols-2 gap-2 pt-1">
                  <button
                    type="button"
                    disabled={cardBusy}
                    onClick={() => handleSingleAction(idx, key, false)}
                    className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-bold border border-emerald-200 dark:border-emerald-800/80 bg-emerald-50/70 dark:bg-emerald-950/30 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-900/50 transition-colors disabled:opacity-50"
                    title="Save product privately as unpublished draft in Saved Scraped Products"
                  >
                    {isThisSingleSaving ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <Save size={12} />
                    )}
                    <span>Save</span>
                  </button>

                  <button
                    type="button"
                    disabled={cardBusy}
                    onClick={() => handleSingleAction(idx, key, true)}
                    className="inline-flex items-center justify-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-bold bg-[#EF233C] hover:bg-[#D90429] text-white transition-colors shadow-2xs disabled:opacity-50"
                    title="Categorize with AI and publish live to the customer store immediately"
                  >
                    {isThisSinglePublishing ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <Rocket size={12} />
                    )}
                    <span>Publish Live</span>
                  </button>
                </div>
              </div>
            </Card>
          )
        })}
      </div>
    </div>
  )
}
