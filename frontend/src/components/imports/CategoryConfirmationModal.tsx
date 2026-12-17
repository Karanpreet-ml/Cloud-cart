import React, { useState, useEffect } from 'react'
import {
  Sparkles,
  Layers,
  CheckCircle2,
  AlertTriangle,
  RotateCw,
  Plus,
  X,
  Package,
  Boxes,
  DollarSign,
  Info,
} from 'lucide-react'
import { Modal } from '../ui/Modal'
import { Button } from '../ui/Button'
import { Input } from '../ui/Input'
import { Label } from '../ui/Label'
import { useToast } from '../toaster/Toaster'
import { importsApi } from '../../api/baseApi'
import { ImportedProduct, CategorizationResult } from '../../types'
import { formatCurrency } from '../../functionality/formatters'

interface CategoryConfirmationModalProps {
  isOpen: boolean
  onClose: () => void
  product: ImportedProduct | null
  onConfirmed: (product: ImportedProduct) => void
}

export const CategoryConfirmationModal: React.FC<CategoryConfirmationModalProps> = ({
  isOpen,
  onClose,
  product,
  onConfirmed,
}) => {
  const { showToast } = useToast()

  const [analyzing, setAnalyzing] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [aiResult, setAiResult] = useState<CategorizationResult | null>(null)

  // Form State
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | ''>('')
  const [subcategory, setSubcategory] = useState<string>('')
  const [stock, setStock] = useState<string>('15')
  const [price, setPrice] = useState<string>('')

  // Trigger Gemini categorization on modal open
  useEffect(() => {
    if (isOpen && product) {
      setStock('15')
      setPrice(product.price ? String(product.price) : '99.99')
      runCategorization(false)
    } else {
      setAiResult(null)
      setSelectedCategoryId('')
      setSubcategory('')
    }
  }, [isOpen, product])

  const runCategorization = async (force: boolean) => {
    if (!product) return
    try {
      setAnalyzing(true)
      const res = await importsApi.categorizeImportedProduct(product.id, force)
      setAiResult(res)

      // Set pre-selected category
      const targetCatId = res.suggested_category_id || res.current_category_id || (res.available_categories[0]?.id ?? '')
      setSelectedCategoryId(targetCatId)
      if (res.subcategory) {
        setSubcategory(res.subcategory)
      }
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to analyze product with Gemini', 'error')
    } finally {
      setAnalyzing(false)
    }
  }

  const handleConfirmAndAdd = async () => {
    if (!product || !selectedCategoryId) {
      showToast('Please select a valid category to proceed', 'error')
      return
    }

    try {
      setSubmitting(true)
      const payload = {
        category_id: Number(selectedCategoryId),
        subcategory: subcategory.trim() || undefined,
        stock: stock ? parseInt(stock, 10) : 15,
        price: price ? parseFloat(price) : Number(product.price),
      }

      const created = await importsApi.confirmAndAddProduct(product.id, payload)
      showToast(`"${created.name}" successfully added to your catalogue!`, 'success')
      onConfirmed(created)
      onClose()
    } catch (err: any) {
      const errorMsg =
        err.response?.data?.detail ||
        err.message ||
        'Failed to confirm and add product to catalogue.'
      showToast(errorMsg, 'error')
    } finally {
      setSubmitting(false)
    }
  }

  if (!product) return null

  const isCategorized = aiResult?.status === 'Categorized'
  const confidencePercent = aiResult ? Math.round(aiResult.confidence * 100) : 0

  const selectedCatObj = aiResult?.available_categories.find(
    (c) => String(c.id) === String(selectedCategoryId)
  )
  const catSlugOrName = (selectedCatObj?.slug || selectedCatObj?.name || '').toLowerCase()
  const isClothingSelected =
    catSlugOrName.includes('clothing') || catSlugOrName.includes('apparel')
  const clothingSubcats = catSlugOrName.includes('womens')
    ? ['Pants & Trousers', 'Jackets', 'T-Shirts', 'Shirts', 'Hoodies & Sweatshirts', 'Dresses & Kurtis']
    : ['Pants & Trousers', 'Jackets', 'T-Shirts', 'Shirts', 'Hoodies & Sweatshirts']

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      title="Add Product & Verify Categorization"
    >
      <div className="space-y-5">
        {/* 1. Product Summary Strip */}
        <div className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200 dark:border-slate-800">
          <div className="w-14 h-14 rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 p-1 shrink-0 flex items-center justify-center">
            <img
              src={product.image_url || '/assets/exact/prod_iphone_full.png'}
              alt={product.name}
              className="max-h-full max-w-full object-contain"
            />
          </div>
          <div className="min-w-0 flex-1">
            <h4 className="text-xs font-bold text-slate-900 dark:text-white truncate">
              {product.name}
            </h4>
            <div className="flex items-center gap-2 mt-0.5 text-xs text-slate-500">
              <span className="font-mono font-bold text-[#EF233C]">
                {formatCurrency(Number(product.price))}
              </span>
              <span>•</span>
              <span className="font-semibold">{product.brand || 'Original Marketplace Item'}</span>
            </div>
          </div>
        </div>

        {/* 2. Gemini AI Categorization Card */}
        {analyzing ? (
          <div className="p-6 rounded-2xl bg-gradient-to-br from-indigo-500/10 via-purple-500/10 to-transparent border border-indigo-200 dark:border-indigo-900/60 text-center space-y-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-indigo-600 to-purple-600 text-white flex items-center justify-center mx-auto shadow-md animate-pulse">
              <Sparkles size={20} className="animate-spin" style={{ animationDuration: '3s' }} />
            </div>
            <div>
              <div className="text-xs font-black text-indigo-950 dark:text-indigo-200">
                Google Gemini AI is Analyzing Product...
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                Mapping product title & description against existing database categories.
              </div>
            </div>
          </div>
        ) : aiResult ? (
          <div
            className={`p-4 rounded-2xl border transition-all ${
              isCategorized
                ? 'bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-transparent border-emerald-200 dark:border-emerald-900/60'
                : 'bg-amber-50/80 dark:bg-amber-950/30 border-amber-200 dark:border-amber-900/60'
            }`}
          >
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2">
                <div
                  className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
                    isCategorized
                      ? 'bg-emerald-600 text-white shadow-xs'
                      : 'bg-amber-500 text-white shadow-xs'
                  }`}
                >
                  {isCategorized ? <Sparkles size={14} /> : <AlertTriangle size={14} />}
                </div>
                <div>
                  <div className="text-xs font-black text-slate-900 dark:text-white flex items-center gap-2">
                    {isCategorized ? 'Gemini AI Category Recommendation' : 'Category Review Required'}
                    {isCategorized && (
                      <span className="px-1.5 py-0.2 rounded text-[10px] font-bold bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-300">
                        {confidencePercent}% match
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-600 dark:text-slate-300 mt-0.5">
                    {aiResult.reason}
                  </div>
                </div>
              </div>

              <Button
                onClick={() => runCategorization(true)}
                variant="ghost"
                size="sm"
                className="text-[11px] font-bold text-slate-500 hover:text-slate-900 dark:hover:text-white flex items-center gap-1 shrink-0"
                title="Force re-query Gemini"
              >
                <RotateCw size={11} /> Re-analyze
              </Button>
            </div>
          </div>
        ) : null}

        {/* 3. Category Confirmation Form */}
        <div className="space-y-4 pt-1">
          {/* Department Dropdown */}
          <div className="space-y-1.5">
            <Label className="text-xs font-bold text-slate-900 dark:text-white flex items-center justify-between">
              <span>Department / Category (Select or Confirm)</span>
              <span className="text-[11px] text-slate-500 font-normal">Stored in Database</span>
            </Label>
            <div className="relative">
              <select
                value={selectedCategoryId}
                onChange={(e) => setSelectedCategoryId(Number(e.target.value))}
                className="w-full h-11 px-3 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:border-[#EF233C]"
              >
                <option value="" disabled>
                  -- Choose Category --
                </option>
                {aiResult?.available_categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name} {aiResult.suggested_category_id === c.id ? '★ (Gemini Recommended)' : ''}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Subcategory & Stock Inputs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label className="text-xs font-bold text-slate-700 dark:text-slate-300">
                {isClothingSelected ? 'Clothing Subcategory (Step 2)' : 'Subcategory / Type (Optional)'}
              </Label>
              {isClothingSelected ? (
                <select
                  value={subcategory}
                  onChange={(e) => setSubcategory(e.target.value)}
                  className="w-full h-10 px-3 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:border-[#EF233C]"
                >
                  <option value="">-- Choose Subcategory --</option>
                  {clothingSubcats.map((sub) => (
                    <option key={sub} value={sub}>
                      {sub}
                    </option>
                  ))}
                </select>
              ) : (
                <Input
                  value={subcategory}
                  onChange={(e) => setSubcategory(e.target.value)}
                  placeholder="e.g. Ultrabooks, Smart Watches"
                  className="text-xs"
                />
              )}
            </div>

            <div className="space-y-1.5">
              <Label className="text-xs font-bold text-slate-700 dark:text-slate-300">
                Initial Inventory Stock
              </Label>
              <Input
                type="number"
                min="1"
                value={stock}
                onChange={(e) => setStock(e.target.value)}
                placeholder="15"
                className="text-xs"
              />
            </div>
          </div>
        </div>

        {/* 4. Action Buttons */}
        <div className="flex items-center justify-end gap-2 pt-4 border-t border-slate-200 dark:border-slate-800">
          <Button
            onClick={onClose}
            disabled={submitting}
            variant="outline"
            size="sm"
            className="text-xs font-bold"
          >
            Cancel
          </Button>
          <Button
            onClick={handleConfirmAndAdd}
            disabled={submitting || analyzing || !selectedCategoryId}
            size="sm"
            className="bg-[#EF233C] hover:bg-[#D90429] text-white font-bold text-xs flex items-center gap-1.5 shadow-sm"
          >
            {submitting ? (
              <>
                <RotateCw size={13} className="animate-spin" />
                Adding Product...
              </>
            ) : (
              <>
                <Plus size={14} />
                Confirm & Add Product to Catalogue
              </>
            )}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
export default CategoryConfirmationModal
