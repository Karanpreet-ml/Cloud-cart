import React, { useState, useEffect, useCallback } from 'react'
import {
  DownloadCloud,
  Search,
  CheckCircle2,
  Package,
  RefreshCw,
  ExternalLink,
  Store,
  Sparkles,
  Globe,
  ArrowRight,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import { Card } from '../../../components/ui/Card'
import { Button } from '../../../components/ui/Button'
import { Badge } from '../../../components/ui/Badge'
import { Input } from '../../../components/ui/Input'
import { PaginationControls } from '../../../components/ui/PaginationControls'
import { useToast } from '../../../components/toaster/Toaster'
import { useStore } from '../../../hooks/useStore'
import { useAuth } from '../../../hooks/useAuth'
import { importsApi } from '../../../api/baseApi'
import { ImportedProduct } from '../../../types'
import { PATHS } from '../../../routes/routes'
import { ImportedProductCard } from '../../../components/imports/ImportedProductCard'
import { CategoryConfirmationModal } from '../../../components/imports/CategoryConfirmationModal'

export const MerchantSavedImportsPage: React.FC = () => {
  const { user } = useAuth()
  const { categories, refreshCatalog } = useStore()
  const { showToast } = useToast()

  const [products, setProducts] = useState<ImportedProduct[]>([])
  const [loading, setLoading] = useState(true)
  const [productToCategorize, setProductToCategorize] = useState<ImportedProduct | null>(null)

  // Filters & Pagination
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCategory, setSelectedCategory] = useState<string>('ALL')
  const [selectedSource, setSelectedSource] = useState<string>('ALL')
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [totalCount, setTotalCount] = useState(0)

  const fetchEligibleImports = useCallback(async () => {
    try {
      setLoading(true)
      const params: Record<string, any> = {
        page,
        size: 12,
      }
      if (searchTerm.trim()) params.search = searchTerm.trim()
      if (selectedCategory !== 'ALL') params.category_id = Number(selectedCategory)
      if (selectedSource !== 'ALL') params.source_platform = selectedSource

      const res = await importsApi.getMerchantImportedProducts(params)
      setProducts(res.items || [])
      setTotalPages(res.pages || 1)
      setTotalCount(res.total || 0)
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'Failed to load eligible imported products', 'error')
    } finally {
      setLoading(false)
    }
  }, [page, searchTerm, selectedCategory, selectedSource, showToast])

  useEffect(() => {
    fetchEligibleImports()
  }, [fetchEligibleImports])

  // Seller Onboard Handler: Add product to seller's personal store catalogue via Gemini Categorization Modal
  const handleAddToCatalogue = (product: ImportedProduct) => {
    setProductToCategorize(product)
  }

  const addedCount = products.filter((p) => p.already_added).length

  return (
    <div className="space-y-6">
      {/* 1. Header & Store Info */}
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
            Browse saved marketplace listings and add them directly to{' '}
            <strong className="text-slate-900 dark:text-white">
              {user?.storeName || 'your store'}
            </strong>{' '}
            catalog using AI categorization.
          </p>
        </div>

        <div className="flex items-center gap-2 self-start sm:self-auto">
          <Link to={PATHS.MERCHANT.IMPORTS}>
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
            onClick={fetchEligibleImports}
            variant="outline"
            size="sm"
            className="flex items-center gap-1.5 text-xs font-bold"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            Refresh
          </Button>
        </div>
      </div>

      {/* 2. Store Integration Status Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-4 border-l-4 border-l-blue-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
            Available to Add
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white mt-1">
            {totalCount}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Approved marketplace products</div>
        </Card>

        <Card className="p-4 border-l-4 border-l-emerald-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-emerald-600 dark:text-emerald-400 uppercase tracking-wider flex items-center gap-1">
            <CheckCircle2 size={12} />
            In Your Catalogue
          </div>
          <div className="text-2xl font-black text-emerald-600 dark:text-emerald-400 mt-1">
            {addedCount}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Active under your store ownership</div>
        </Card>

        <Card className="p-4 border-l-4 border-l-purple-500 bg-white dark:bg-slate-900">
          <div className="text-[11px] font-bold text-purple-600 dark:text-purple-400 uppercase tracking-wider flex items-center gap-1">
            <Sparkles size={12} />
            AI Categorization
          </div>
          <div className="text-sm font-bold text-slate-900 dark:text-white mt-1 flex items-center gap-1">
            <span>Enabled on Click</span>
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">Runs strictly when you click Add Product</div>
        </Card>
      </div>

      {/* 3. Search and Filters */}
      <Card className="p-4 bg-white dark:bg-slate-900 space-y-4 shadow-xs">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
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
              placeholder="Search by title, brand, or ASIN..."
              className="pl-9 text-xs"
            />
          </div>

          <div>
            <select
              value={selectedCategory}
              onChange={(e) => {
                setSelectedCategory(e.target.value)
                setPage(1)
              }}
              className="w-full text-xs py-2 px-3 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 focus:outline-none focus:ring-1 focus:ring-red-500"
            >
              <option value="ALL">All Categories</option>
              {categories.map((c) => (
                <option key={c.id} value={String(c.id)}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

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
            {searchTerm || selectedCategory !== 'ALL' || selectedSource !== 'ALL'
              ? 'No products match your active search filters.'
              : 'You have not saved any scraped products yet. Go to the Product Scraper to paste an Amazon or Flipkart URL and scrape items.'}
          </p>
          <div className="mt-4">
            <Link to={PATHS.MERCHANT.IMPORTS}>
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
              mode="SELLER"
              onAddProduct={(p) => handleAddToCatalogue(p)}
            />
          ))}
        </div>
      )}

      {/* 5. Pagination */}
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

      {/* 6. AI Categorization & Confirm Modal */}
      {productToCategorize && (
        <CategoryConfirmationModal
          isOpen={!!productToCategorize}
          onClose={() => setProductToCategorize(null)}
          product={productToCategorize}
          onConfirmed={(createdProduct) => {
            setProducts((prev) =>
              prev.map((p) =>
                String(p.id) === String(productToCategorize.id)
                  ? { ...p, already_added: true, seller_product_id: createdProduct.id }
                  : p
              )
            )
            setProductToCategorize(null)
            refreshCatalog()
            showToast(
              `"${createdProduct.name}" added to your store catalogue under ${createdProduct.category?.name || 'Category'}!`,
              'success'
            )
          }}
        />
      )}
    </div>
  )
}

export default MerchantSavedImportsPage
