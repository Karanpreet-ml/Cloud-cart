import React, { useState, useEffect, useCallback } from 'react'
import { Link } from 'react-router-dom'
import {
  DownloadCloud,
  Search,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  Trash2,
  ExternalLink,
  Globe,
  Sparkles,
  Layers,
  RotateCcw,
} from 'lucide-react'
import { Card } from '../../../components/ui/Card'
import { Button } from '../../../components/ui/Button'
import { Badge } from '../../../components/ui/Badge'
import { Modal } from '../../../components/ui/Modal'
import { Input } from '../../../components/ui/Input'
import { PaginationControls } from '../../../components/ui/PaginationControls'
import { useToast } from '../../../components/toaster/Toaster'
import { useStore } from '../../../hooks/useStore'
import { importsApi } from '../../../api/baseApi'
import { ImportedProduct, ImportStats } from '../../../types'
import { formatCurrency } from '../../../functionality/formatters'
import { ImportedProductCard } from '../../../components/imports/ImportedProductCard'
import { CategoryConfirmationModal } from '../../../components/imports/CategoryConfirmationModal'
import { PATHS } from '../../../routes/routes'
import {
  CLOTHING_GENDER_OPTIONS,
  getSubcategoriesForDepartment,
  isClothingSlug,
} from '../../../constants/clothingCategories'

export const AdminSavedImportsPage: React.FC = () => {
  const { categories } = useStore()
  const { showToast } = useToast()

  const [products, setProducts] = useState<ImportedProduct[]>([])
  const [stats, setStats] = useState<ImportStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState(false)
  const [recategorizing, setRecategorizing] = useState(false)
  const [productToCategorize, setProductToCategorize] = useState<ImportedProduct | null>(null)

  // Two-step Category Hierarchy + Filters & Pagination
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL')
  const [selectedSubcategory, setSelectedSubcategory] = useState<string>('ALL')
  const [selectedSource, setSelectedSource] = useState<string>('ALL')
  const [selectedStatus, setSelectedStatus] = useState<string>('ALL')
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [totalCount, setTotalCount] = useState(0)

  // Modals
  const [reviewingProduct, setReviewingProduct] = useState<ImportedProduct | null>(null)
  const [productToDelete, setProductToDelete] = useState<ImportedProduct | null>(null)
  const [confirmClearUnapproved, setConfirmClearUnapproved] = useState(false)

  const fetchImports = useCallback(async () => {
    try {
      setLoading(true)
      const params: Record<string, any> = {
        page,
        size: 12,
      }
      if (searchTerm.trim()) params.search = searchTerm.trim()
      if (selectedCategory !== 'ALL') {
        if (isClothingSlug(selectedCategory)) {
          params.category_slug = selectedCategory
        } else {
          params.category_id = Number(selectedCategory)
        }
      }
      if (selectedSubcategory !== 'ALL') {
        params.subcategory = selectedSubcategory
      }
      if (selectedSource !== 'ALL') params.source_platform = selectedSource
      if (selectedStatus !== 'ALL') params.import_status = selectedStatus

      const [res, statsRes] = await Promise.all([
        importsApi.getAdminImportedProducts(params),
        importsApi.getImportStats().catch(() => null),
      ])

      setProducts(res.items || [])
      setTotalPages(res.pages || 1)
      setTotalCount(res.total || 0)
      if (statsRes) setStats(statsRes)
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to load saved products', 'error')
    } finally {
      setLoading(false)
    }
  }, [page, searchTerm, selectedCategory, selectedSubcategory, selectedSource, selectedStatus, showToast])

  useEffect(() => {
    fetchImports()
  }, [fetchImports])

  // Approve / Reject Status Handler
  const handleStatusChange = async (product: ImportedProduct, newStatus: string) => {
    try {
      setActionLoading(true)
      const updated = await importsApi.updateImportStatus(product.id, newStatus)
      setProducts((prev) =>
        prev.map((p) => (String(p.id) === String(product.id) ? { ...p, ...updated } : p))
      )
      if (reviewingProduct && String(reviewingProduct.id) === String(product.id)) {
        setReviewingProduct((prev) => (prev ? { ...prev, ...updated } : null))
      }
      showToast(
        `Product marked as ${newStatus === 'APPROVED' ? 'Approved & Added to Store' : 'Rejected'}`,
        newStatus === 'APPROVED' ? 'success' : 'info'
      )
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to update import status', 'error')
    } finally {
      setActionLoading(false)
    }
  }

  // Approve with Automatic Gemini AI Categorization
  const handleApproveWithAI = async (product: ImportedProduct) => {
    try {
      setActionLoading(true)
      const updated = await importsApi.approveAndCategorizeAdmin(product.id)
      setProducts((prev) =>
        prev.map((p) => (String(p.id) === String(product.id) ? { ...p, ...updated } : p))
      )
      if (reviewingProduct && String(reviewingProduct.id) === String(product.id)) {
        setReviewingProduct((prev) => (prev ? { ...prev, ...updated } : null))
      }
      showToast(
        `Product approved & assigned to "${updated.category_name || 'Category'}" with Gemini AI! Published to live store.`,
        'success'
      )
    } catch (err: any) {
      await handleStatusChange(product, 'APPROVED')
    } finally {
      setActionLoading(false)
    }
  }

  // Delete Individual Product Handler
  const handleDeleteProduct = async () => {
    if (!productToDelete) return
    try {
      setActionLoading(true)
      await importsApi.deleteImportedProduct(productToDelete.id)
      setProducts((prev) => prev.filter((p) => String(p.id) !== String(productToDelete.id)))
      setTotalCount((prev) => Math.max(0, prev - 1))
      showToast('Imported product permanently deleted', 'success')
      setProductToDelete(null)
      if (reviewingProduct && String(reviewingProduct.id) === String(productToDelete.id)) {
        setReviewingProduct(null)
      }
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to delete imported product', 'error')
    } finally {
      setActionLoading(false)
    }
  }

  // Clear All Unapproved Products Handler
  const handleClearAllUnapproved = async () => {
    try {
      setActionLoading(true)
      const res = await importsApi.clearUnapprovedImports()
      showToast(res.message || 'Cleared all unapproved imported products.', 'success')
      setConfirmClearUnapproved(false)
      fetchImports()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to clear unapproved imports', 'error')
    } finally {
      setActionLoading(false)
    }
  }

  // Deep AI Clothing Re-Categorize Handler
  const handleDeepAiRecategorize = async () => {
    try {
      setRecategorizing(true)
      const res = await importsApi.recategorizeClothingAdmin(true)
      showToast(res.message || `Deep AI categorized ${res.updated_count} apparel items.`, 'success')
      fetchImports()
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to run deep clothing categorization.', 'error')
    } finally {
      setRecategorizing(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* 1. Header with Title & Quick Navigation */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 rounded-lg bg-red-100 dark:bg-red-950/60 text-[#EF233C] flex items-center justify-center font-bold">
              <DownloadCloud size={18} />
            </div>
            <h1 className="text-2xl font-black text-slate-900 dark:text-white">
              Saved Scraped Products
            </h1>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            View and review saved marketplace imports, assign categories, and manually approve products to publish them to the live store.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
          <Button
            onClick={handleDeepAiRecategorize}
            isLoading={recategorizing}
            size="sm"
            className="bg-slate-900 dark:bg-slate-800 hover:bg-[#EF233C] text-white flex items-center gap-1.5 text-xs font-bold shadow-xs"
            title="Run Deep AI analysis to split Clothing into Men's / Women's Clothing and Pants, Jackets, T-Shirts, Shirts"
          >
            <Sparkles size={13} className="text-amber-400" />
            Deep AI Categorize Clothing
          </Button>
          <Link to={PATHS.ADMIN.IMPORTS}>
            <Button
              variant="outline"
              size="sm"
              className="flex items-center gap-1.5 text-xs font-bold text-slate-700 dark:text-slate-300"
            >
              <Globe size={13} className="text-[#EF233C]" />
              Scrape New Products
            </Button>
          </Link>
          <Button
            onClick={fetchImports}
            variant="outline"
            size="sm"
            className="flex items-center gap-1.5 text-xs font-bold"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </Button>
        </div>
      </div>

      {/* 2. Metrics Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <Card className="p-4 border-l-4 border-l-blue-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
            Total Saved
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white mt-1">
            {stats ? stats.total_imported : totalCount}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Saved marketplace products</div>
        </Card>

        <Card className="p-4 border-l-4 border-l-amber-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-amber-600 dark:text-amber-400 uppercase tracking-wider flex items-center gap-1">
            <AlertTriangle size={12} />
            Duplicate Review
          </div>
          <div className="text-2xl font-black text-amber-600 dark:text-amber-400 mt-1">
            {stats ? stats.pending_review : 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">High similarity flagged</div>
        </Card>

        <Card className="p-4 border-l-4 border-l-emerald-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-emerald-600 dark:text-emerald-400 uppercase tracking-wider flex items-center gap-1">
            <CheckCircle2 size={12} />
            Approved
          </div>
          <div className="text-2xl font-black text-emerald-600 dark:text-emerald-400 mt-1">
            {stats ? stats.approved : 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Published to live storefront</div>
        </Card>

        <Card className="p-4 border-l-4 border-l-red-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-red-600 dark:text-red-400 uppercase tracking-wider flex items-center gap-1">
            <XCircle size={12} />
            Rejected
          </div>
          <div className="text-2xl font-black text-red-600 dark:text-red-400 mt-1">
            {stats ? stats.rejected : 0}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Excluded from platform</div>
        </Card>
      </div>

      {/* 3. Two-Step Clothing Hierarchy, Filters & Clear Unapproved Bar */}
      <Card className="p-4 bg-white dark:bg-slate-900 space-y-4 shadow-xs">
        {/* Step 1: Quick Men's / Women's Clothing Department Selector */}
        <div className="flex flex-wrap items-center gap-2 pb-3 border-b border-slate-100 dark:border-slate-800">
          <span className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 mr-1">
            Step 1 — Category:
          </span>
          <button
            type="button"
            onClick={() => {
              setSelectedCategory('ALL')
              setSelectedSubcategory('ALL')
              setPage(1)
            }}
            className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-all ${
              selectedCategory === 'ALL'
                ? 'bg-[#EF233C] text-white border-[#EF233C] shadow-xs'
                : 'bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]/40'
            }`}
          >
            All Categories
          </button>
          {CLOTHING_GENDER_OPTIONS.map((opt) => (
            <button
              key={opt.slug}
              type="button"
              onClick={() => {
                setSelectedCategory(opt.slug)
                setSelectedSubcategory('ALL')
                setPage(1)
              }}
              className={`px-3 py-1.5 rounded-full text-xs font-bold border transition-all ${
                selectedCategory === opt.slug
                  ? 'bg-[#EF233C] text-white border-[#EF233C] shadow-xs'
                  : 'bg-slate-50 dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]/40'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {/* Step 2: Clothing Subcategories (shown smoothly when Men's / Women's / All Clothing selected) */}
        {isClothingSlug(selectedCategory) && (
          <div className="flex flex-wrap items-center gap-2 pb-3 border-b border-slate-100 dark:border-slate-800 animate-in fade-in-50 duration-150">
            <span className="text-[11px] font-extrabold uppercase tracking-wider text-[#EF233C] flex items-center gap-1 mr-1">
              <Layers size={12} />
              Step 2 — Subcategory:
            </span>
            <button
              type="button"
              onClick={() => {
                setSelectedSubcategory('ALL')
                setPage(1)
              }}
              className={`px-3 py-1 rounded-full text-[11px] font-bold border transition-all ${
                selectedSubcategory === 'ALL'
                  ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white'
                  : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]'
              }`}
            >
              All Types
            </button>
            {getSubcategoriesForDepartment(selectedCategory).map((sub) => (
              <button
                key={sub}
                type="button"
                onClick={() => {
                  setSelectedSubcategory(sub)
                  setPage(1)
                }}
                className={`px-3 py-1 rounded-full text-[11px] font-bold border transition-all ${
                  selectedSubcategory === sub
                    ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white'
                    : 'bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]'
                }`}
              >
                {sub}
              </button>
            ))}
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {/* Search Box */}
          <div className="relative">
            <Search
              size={14}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
            />
            <Input
              value={searchTerm}
              onChange={(e) => {
                setSearchTerm(e.target.value)
                setPage(1)
              }}
              placeholder="Search title, brand, or ASIN..."
              className="pl-9 text-xs"
            />
          </div>

          {/* Non-Clothing / Department Selector */}
          <div>
            <select
              value={isClothingSlug(selectedCategory) ? selectedCategory : selectedCategory}
              onChange={(e) => {
                setSelectedCategory(e.target.value)
                setSelectedSubcategory('ALL')
                setPage(1)
              }}
              className="w-full text-xs py-2 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-red-500"
            >
              <option value="ALL">All Departments</option>
              <option value="mens-clothing">Men&apos;s Clothing</option>
              <option value="womens-clothing">Women&apos;s Clothing</option>
              <option value="clothing">All Clothing</option>
              {categories
                .filter((c) => !isClothingSlug(c.slug))
                .map((c) => (
                  <option key={c.id} value={String(c.id)}>
                    {c.name}
                  </option>
                ))}
            </select>
          </div>

          {/* Marketplace Filter */}
          <div>
            <select
              value={selectedSource}
              onChange={(e) => {
                setSelectedSource(e.target.value)
                setPage(1)
              }}
              className="w-full text-xs py-2 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-red-500"
            >
              <option value="ALL">All Marketplaces</option>
              <option value="AMAZON">Amazon Only</option>
              <option value="FLIPKART">Flipkart Only</option>
            </select>
          </div>

          {/* Review Status Filter */}
          <div>
            <select
              value={selectedStatus}
              onChange={(e) => {
                setSelectedStatus(e.target.value)
                setPage(1)
              }}
              className="w-full text-xs py-2 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-red-500"
            >
              <option value="ALL">All Review Statuses</option>
              <option value="PENDING_REVIEW">Pending Review</option>
              <option value="FLAGGED_DUPLICATE">Flagged Duplicate</option>
              <option value="APPROVED">Approved (Live in Store)</option>
              <option value="REJECTED">Rejected</option>
            </select>
          </div>
        </div>

        {/* Clear Unapproved & Reset Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 dark:border-slate-800 text-xs">
          <div className="flex items-center gap-3">
            <span className="text-slate-500 dark:text-slate-400">
              Showing {products.length} of {totalCount} saved items
            </span>
            {(searchTerm || selectedCategory !== 'ALL' || selectedSubcategory !== 'ALL' || selectedSource !== 'ALL' || selectedStatus !== 'ALL') && (
              <button
                type="button"
                onClick={() => {
                  setSearchTerm('')
                  setSelectedCategory('ALL')
                  setSelectedSubcategory('ALL')
                  setSelectedSource('ALL')
                  setSelectedStatus('ALL')
                  setPage(1)
                }}
                className="inline-flex items-center gap-1 text-[#EF233C] font-bold hover:underline"
              >
                <RotateCcw size={12} /> Reset Filters
              </button>
            )}
          </div>
          {totalCount > 0 && (
            <button
              type="button"
              onClick={() => setConfirmClearUnapproved(true)}
              className="text-red-500 hover:text-red-700 dark:text-red-400 dark:hover:text-red-300 font-semibold inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-red-200 dark:border-red-900/50 hover:bg-red-50 dark:hover:bg-red-950/30 transition-colors"
            >
              <Trash2 size={13} />
              Clear All Unapproved Imports
            </button>
          )}
        </div>
      </Card>

      {/* 4. Products Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Card key={i} className="p-4 space-y-3 animate-pulse bg-white dark:bg-slate-900">
              <div className="w-full h-44 bg-slate-200 dark:bg-slate-800 rounded-lg" />
              <div className="h-4 bg-slate-200 dark:bg-slate-800 rounded w-3/4" />
              <div className="h-3 bg-slate-200 dark:bg-slate-800 rounded w-1/2" />
              <div className="h-8 bg-slate-200 dark:bg-slate-800 rounded" />
            </Card>
          ))}
        </div>
      ) : products.length === 0 ? (
        <Card className="p-12 text-center bg-white dark:bg-slate-900">
          <div className="w-12 h-12 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-400 flex items-center justify-center mx-auto mb-3">
            <DownloadCloud size={24} />
          </div>
          <h3 className="text-sm font-bold text-slate-900 dark:text-white">
            No saved scraped products found
          </h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-sm mx-auto">
            {searchTerm || selectedCategory !== 'ALL' || selectedSource !== 'ALL' || selectedStatus !== 'ALL'
              ? 'No products match your active search or filter criteria. Try adjusting your filters.'
              : 'You have not saved any scraped products yet. Go to the Product Scraper to paste an Amazon or Flipkart URL and scrape items.'}
          </p>
          <div className="mt-4">
            <Link to={PATHS.ADMIN.IMPORTS}>
              <Button size="sm" className="inline-flex items-center gap-1.5 text-xs font-bold">
                <Globe size={14} />
                Go to Product Scraper
              </Button>
            </Link>
          </div>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {products.map((product, idx) => (
            <ImportedProductCard
              key={product.id}
              product={product}
              itemNumber={(page - 1) * 12 + idx + 1}
              mode="ADMIN"
              onApprove={(p) => handleApproveWithAI(p)}
              onReject={(p) => handleStatusChange(p, 'REJECTED')}
              onDelete={(p) => setProductToDelete(p)}
              onCategorize={(p) => setProductToCategorize(p)}
              onReview={(p) => setReviewingProduct(p)}
            />
          ))}
        </div>
      )}

      {/* 5. Pagination Controls */}
      <PaginationControls
        currentPage={page}
        totalPages={totalPages}
        totalItems={totalCount}
        pageSize={12}
        itemLabel="saved products"
        loading={loading}
        onPageChange={(nextPage) => {
          setPage(nextPage)
          window.scrollTo({ top: 0, behavior: 'smooth' })
        }}
      />

      {/* 6. Review Details Modal */}
      {reviewingProduct && (
        <Modal
          isOpen={!!reviewingProduct}
          onClose={() => setReviewingProduct(null)}
          title="Import Governance & Product Verification"
          size="lg"
        >
          <div className="space-y-4 text-xs">
            <div className="flex gap-4">
              <div className="w-28 h-28 shrink-0 rounded-lg border border-slate-200 dark:border-slate-700 overflow-hidden bg-slate-50 dark:bg-slate-800 flex items-center justify-center p-2">
                <img
                  src={reviewingProduct.image_url || '/placeholder.png'}
                  alt={reviewingProduct.name}
                  className="max-h-full max-w-full object-contain"
                />
              </div>
              <div className="flex-1 space-y-1.5">
                <div className="flex items-center gap-2">
                  <Badge variant="outline" className="text-[10px] font-bold">
                    {reviewingProduct.source_platform}
                  </Badge>
                  <span className="font-mono text-[11px] text-slate-500">
                    ID: {reviewingProduct.source_id}
                  </span>
                  <Badge
                    variant={
                      reviewingProduct.import_status === 'APPROVED'
                        ? 'success'
                        : reviewingProduct.import_status === 'FLAGGED_DUPLICATE'
                        ? 'warning'
                        : reviewingProduct.import_status === 'REJECTED'
                        ? 'danger'
                        : 'outline'
                    }
                    className="text-[10px]"
                  >
                    {reviewingProduct.import_status}
                  </Badge>
                </div>
                <h3 className="font-bold text-sm text-slate-900 dark:text-white leading-snug">
                  {reviewingProduct.name}
                </h3>
                <div className="text-slate-500 text-[11px]">
                  Brand:{' '}
                  <span className="font-semibold text-slate-700 dark:text-slate-300">
                    {reviewingProduct.brand || 'Unspecified'}
                  </span>
                </div>
                <div className="flex items-center gap-2 text-base font-black text-slate-900 dark:text-white">
                  <span>{formatCurrency(reviewingProduct.price)}</span>
                  {reviewingProduct.original_price && (
                    <span className="text-xs font-normal text-slate-400 line-through">
                      {formatCurrency(reviewingProduct.original_price)}
                    </span>
                  )}
                </div>
              </div>
            </div>

            {/* Category Status */}
            <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 border border-slate-200 dark:border-slate-700 space-y-1">
              <div className="font-bold text-slate-700 dark:text-slate-300 flex items-center justify-between">
                <span>Assigned Category</span>
                <span className="text-[#EF233C] font-semibold">{reviewingProduct.category_name || 'Unassigned'}</span>
              </div>
              {reviewingProduct.source_metadata?.ai_categorization?.reason && (
                <div className="text-[11px] text-slate-500 dark:text-slate-400">
                  AI Note: {reviewingProduct.source_metadata.ai_categorization.reason}
                </div>
              )}
            </div>

            {/* Description */}
            <div className="space-y-1">
              <span className="font-bold text-slate-700 dark:text-slate-300">Product Details</span>
              <p className="text-slate-600 dark:text-slate-400 bg-slate-50 dark:bg-slate-800/40 p-2.5 rounded-lg border border-slate-100 dark:border-slate-800 leading-relaxed max-h-36 overflow-y-auto">
                {reviewingProduct.description || 'No detailed specifications provided.'}
              </p>
            </div>

            {/* Modal Actions */}
            <div className="flex items-center justify-between pt-3 border-t border-slate-200 dark:border-slate-800">
              {reviewingProduct.source_url ? (
                <a
                  href={reviewingProduct.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-blue-600 dark:text-blue-400 flex items-center gap-1 hover:underline"
                >
                  <ExternalLink size={13} />
                  View Original Listing
                </a>
              ) : <div />}

              <div className="flex items-center gap-2">
                <Button
                  onClick={() => {
                    const p = reviewingProduct
                    setReviewingProduct(null)
                    setProductToCategorize(p)
                  }}
                  variant="outline"
                  size="sm"
                >
                  Change Category
                </Button>
                {reviewingProduct.import_status !== 'APPROVED' && (
                  <Button
                    onClick={() => handleApproveWithAI(reviewingProduct)}
                    isLoading={actionLoading}
                    size="sm"
                    className="bg-emerald-600 hover:bg-emerald-700 text-white"
                  >
                    Approve & Publish to Store
                  </Button>
                )}
                {reviewingProduct.import_status !== 'REJECTED' && (
                  <Button
                    onClick={() => handleStatusChange(reviewingProduct, 'REJECTED')}
                    isLoading={actionLoading}
                    variant="outline"
                    size="sm"
                    className="text-red-600 hover:bg-red-50"
                  >
                    Reject
                  </Button>
                )}
              </div>
            </div>
          </div>
        </Modal>
      )}

      {/* 7. Category Confirmation / Recategorization Modal */}
      {productToCategorize && (
        <CategoryConfirmationModal
          isOpen={!!productToCategorize}
          onClose={() => setProductToCategorize(null)}
          product={productToCategorize}
          onConfirmed={(updatedProduct) => {
            setProducts((prev) =>
              prev.map((p) =>
                String(p.id) === String(updatedProduct.id) ? { ...p, ...updatedProduct } : p
              )
            )
            setProductToCategorize(null)
            fetchImports()
          }}
        />
      )}

      {/* 8. Delete Confirmation Modal */}
      {productToDelete && (
        <Modal
          isOpen={!!productToDelete}
          onClose={() => setProductToDelete(null)}
          title="Delete Imported Product"
          size="sm"
        >
          <div className="space-y-4 text-xs">
            <p className="text-slate-600 dark:text-slate-400">
              Are you sure you want to permanently delete{' '}
              <strong className="text-slate-900 dark:text-white">
                "{productToDelete.name}"
              </strong>{' '}
              from the imported catalogue? This action cannot be undone.
            </p>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setProductToDelete(null)}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                size="sm"
                onClick={handleDeleteProduct}
                isLoading={actionLoading}
              >
                Delete Record
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* 9. Clear All Unapproved Confirmation Modal */}
      {confirmClearUnapproved && (
        <Modal
          isOpen={confirmClearUnapproved}
          onClose={() => setConfirmClearUnapproved(false)}
          title="Clear All Unapproved Products"
          size="sm"
        >
          <div className="space-y-4 text-xs">
            <div className="p-3 rounded-lg bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-200 flex items-start gap-2">
              <AlertTriangle size={16} className="shrink-0 mt-0.5" />
              <div>
                <div className="font-bold">Permanent Deletion Warning</div>
                <div className="text-[11px] mt-0.5">
                  This will permanently delete all unapproved, pending imported products from the database. Approved products already in the store will NOT be affected.
                </div>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirmClearUnapproved(false)}
                disabled={actionLoading}
              >
                Cancel
              </Button>
              <Button
                variant="danger"
                size="sm"
                onClick={handleClearAllUnapproved}
                isLoading={actionLoading}
              >
                Clear All Unapproved
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

export default AdminSavedImportsPage
