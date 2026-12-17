import React, { useState, useMemo, useEffect } from 'react'
import {
  Plus,
  Edit2,
  Trash2,
  Search,
  Pause,
  Play,
  Package,
  Upload,
  CheckCircle,
  AlertTriangle,
  X,
  Star,
  Sparkles,
  Loader2,
  RotateCcw,
  Layers,
} from 'lucide-react'
import { useStore } from '../../../hooks/useStore'
import { formatCurrency } from '../../../functionality/formatters'
import { Card } from '../../../components/ui/Card'
import { Button } from '../../../components/ui/Button'
import { Badge } from '../../../components/ui/Badge'
import { Modal } from '../../../components/ui/Modal'
import { Input } from '../../../components/ui/Input'
import { Label } from '../../../components/ui/Label'
import { PaginationControls } from '../../../components/ui/PaginationControls'
import { Product } from '../../../types'
import { productFormSchema, validateWithZod } from '../../../validations'
import { productsApi } from '../../../api/baseApi'
import { useToast } from '../../../components/toaster/Toaster'
import {
  isClothingSlug,
  getSubcategoriesForDepartment,
} from '../../../constants/clothingCategories'

const PAGE_SIZE = 15

export const AdminProductsPage: React.FC = () => {
  const {
    products,
    categories,
    addProduct,
    updateProduct,
    deleteProduct,
    toggleProductPause,
    updateStock,
  } = useStore()
  const { showToast } = useToast()

  // Catalog filters & pagination
  const [searchTerm, setSearchTerm] = useState('')
  const [selectedCategory, setSelectedCategory] = useState('ALL')
  const [selectedSubcategory, setSelectedSubcategory] = useState('ALL')
  const [stockFilter, setStockFilter] = useState<'ALL' | 'HEALTHY' | 'LOW' | 'OUT'>('ALL')
  const [page, setPage] = useState(1)

  // Modal state
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [productToDelete, setProductToDelete] = useState<Product | null>(null)
  const [saving, setSaving] = useState(false)
  const [detectingAi, setDetectingAi] = useState(false)
  const [aiSuggestionNote, setAiSuggestionNote] = useState<string | null>(null)

  // Form State
  const [name, setName] = useState('')
  const [price, setPrice] = useState('999')
  const [originalPrice, setOriginalPrice] = useState('')
  const [stock, setStock] = useState('25')
  const [category, setCategory] = useState('clothing')
  const [subcategory, setSubcategory] = useState('')
  const [brand, setBrand] = useState('')
  const [badge, setBadge] = useState('')
  const [description, setDescription] = useState('')
  const [primaryImage, setPrimaryImage] = useState('')
  const [galleryImages, setGalleryImages] = useState<string[]>([])
  const [manualImageUrl, setManualImageUrl] = useState('')
  const [isUploading, setIsUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')

  // Inventory breakdown metrics
  const totalItems = products.length
  const healthyStock = products.filter((p) => (p.stock || 0) > 15).length
  const lowStock = products.filter((p) => (p.stock || 0) > 0 && (p.stock || 0) <= 15).length
  const outOfStock = products.filter((p) => (p.stock || 0) <= 0).length

  // Reset subcategory when switching away from Clothing departments
  useEffect(() => {
    if (selectedCategory !== 'ALL' && !isClothingSlug(selectedCategory)) {
      setSelectedSubcategory('ALL')
    }
    setPage(1)
  }, [selectedCategory])

  useEffect(() => {
    setPage(1)
  }, [searchTerm, stockFilter, selectedSubcategory])

  const filteredProducts = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    return products.filter((p) => {
      const matchesSearch =
        !q ||
        p.name.toLowerCase().includes(q) ||
        p.slug.toLowerCase().includes(q) ||
        (p.brand && p.brand.toLowerCase().includes(q)) ||
        (p.subcategory && p.subcategory.toLowerCase().includes(q))

      let matchesCategory = true
      if (selectedCategory === 'clothing') {
        matchesCategory = isClothingSlug(p.category)
      } else if (selectedCategory !== 'ALL') {
        matchesCategory = p.category === selectedCategory
      }

      const matchesSubcategory =
        selectedSubcategory === 'ALL' ||
        (p.subcategory || '').toLowerCase() === selectedSubcategory.toLowerCase()

      const s = p.stock || 0
      const matchesStock =
        stockFilter === 'ALL' ||
        (stockFilter === 'HEALTHY' && s > 15) ||
        (stockFilter === 'LOW' && s > 0 && s <= 15) ||
        (stockFilter === 'OUT' && s <= 0)

      return matchesSearch && matchesCategory && matchesSubcategory && matchesStock
    })
  }, [products, searchTerm, selectedCategory, selectedSubcategory, stockFilter])

  const totalPages = Math.max(1, Math.ceil(filteredProducts.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const paginatedProducts = useMemo(
    () => filteredProducts.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [filteredProducts, safePage]
  )

  const resolveDepartmentSlug = (p: Product): string => {
    const matched = categories.find(
      (c) =>
        (p.categoryId && String(c.id) === String(p.categoryId)) ||
        c.slug.toLowerCase() === (p.category || '').toLowerCase() ||
        c.name.toLowerCase() === (p.category || '').toLowerCase()
    )
    return matched?.slug || p.category || categories[0]?.slug || 'clothing'
  }

  const openAddModal = () => {
    setEditingProduct(null)
    setName('')
    setPrice('999')
    setOriginalPrice('')
    setStock('25')
    setCategory(
      categories.find((c) => c.slug === 'mens-clothing')?.slug ||
        categories[0]?.slug ||
        'clothing'
    )
    setSubcategory('Pants & Trousers')
    setBrand('')
    setBadge('')
    setDescription('')
    setPrimaryImage('')
    setGalleryImages([])
    setManualImageUrl('')
    setUploadMessage('')
    setAiSuggestionNote(null)
    setIsModalOpen(true)
  }

  const openEditModal = (p: Product) => {
    const deptSlug = resolveDepartmentSlug(p)
    setEditingProduct(p)
    setName(p.name)
    setPrice(String(p.price))
    setOriginalPrice(p.originalPrice ? String(p.originalPrice) : '')
    setStock(String(p.stock ?? 0))
    setCategory(deptSlug)
    setSubcategory(p.subcategory || '')
    setBrand(p.brand || '')
    setBadge(p.badge || '')
    setDescription(p.description || '')
    setPrimaryImage(p.image || '')
    setGalleryImages(p.image ? [p.image] : [])
    setManualImageUrl('')
    setUploadMessage('')
    setAiSuggestionNote(null)
    setIsModalOpen(true)
  }

  const handleAiAutoDetect = async () => {
    if (!name.trim()) {
      showToast('Enter a product title first so AI can classify it.', 'warning')
      return
    }
    try {
      setDetectingAi(true)
      setAiSuggestionNote(null)
      const res = await productsApi.suggestCategory({
        name: name.trim(),
        description: description.trim() || undefined,
        brand: brand.trim() || undefined,
        image_url: primaryImage || galleryImages[0] || undefined,
      })
      if (res.category_slug) {
        setCategory(res.category_slug)
      }
      if (res.subcategory) {
        setSubcategory(res.subcategory)
      }
      setAiSuggestionNote(
        `AI detected ${res.category_name}${res.subcategory ? ` • ${res.subcategory}` : ''} (${Math.round(res.confidence * 100)}% confidence)`
      )
      showToast(
        `Assigned ${res.category_name}${res.subcategory ? ` -> ${res.subcategory}` : ''}`,
        'success'
      )
    } catch (err: any) {
      showToast(err.response?.data?.detail || 'AI category detection failed.', 'error')
    } finally {
      setDetectingAi(false)
    }
  }

  const handleMultipleImageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files
    if (!files || files.length === 0) return

    setIsUploading(true)
    setUploadMessage(`Uploading ${files.length} image(s)...`)

    try {
      const fileList = Array.from(files)
      const res = await productsApi.uploadMultipleProductImages(fileList)

      if (res.image_urls && res.image_urls.length > 0) {
        setGalleryImages((prev) => [...prev, ...res.image_urls])
        if (!primaryImage) {
          setPrimaryImage(res.image_urls[0])
        }
        setUploadMessage(`Uploaded ${res.count} image(s).`)
      }
    } catch (err: any) {
      setUploadMessage(err.response?.data?.detail || 'Failed to upload images.')
    } finally {
      setIsUploading(false)
    }
  }

  const addManualImage = () => {
    const url = manualImageUrl.trim()
    if (!url) return
    if (!galleryImages.includes(url)) {
      setGalleryImages((prev) => [...prev, url])
    }
    if (!primaryImage) setPrimaryImage(url)
    setManualImageUrl('')
  }

  const removeGalleryImage = (index: number) => {
    const target = galleryImages[index]
    const updated = galleryImages.filter((_, i) => i !== index)
    setGalleryImages(updated)
    if (primaryImage === target) {
      setPrimaryImage(updated[0] || '')
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    const chosenImage =
      primaryImage || galleryImages[0] || '/assets/exact/prod_iphone_full.png'

    const validation = validateWithZod(productFormSchema, {
      name,
      price,
      stock,
      category,
      description: description.trim() || `${name} specifications and details.`,
      image: chosenImage,
    })

    if (!validation.success) {
      showToast(validation.errorMessage, 'error')
      return
    }

    const matchedCat = categories.find(
      (c) =>
        c.slug.toLowerCase() === category.toLowerCase() ||
        c.name.toLowerCase() === category.toLowerCase()
    )

    try {
      setSaving(true)
      const commonPayload = {
        name: name.trim(),
        price: parseFloat(price) || 0,
        originalPrice: originalPrice ? parseFloat(originalPrice) : undefined,
        stock: parseInt(stock, 10) || 0,
        category,
        categoryId: matchedCat?.rawId || (matchedCat ? Number(matchedCat.id) : undefined),
        subcategory: isClothingSlug(category) ? subcategory.trim() || undefined : undefined,
        brand: brand.trim() || undefined,
        badge: badge.trim() || undefined,
        description: description.trim() || `${name.trim()} specifications and details.`,
        image: chosenImage,
      }

      if (editingProduct) {
        await updateProduct({
          id: editingProduct.id,
          ...commonPayload,
        })
      } else {
        await addProduct({
          ...commonPayload,
          storeName: 'CloudCart Direct',
        })
      }
      setIsModalOpen(false)
    } catch {
      // StoreContext handles error toast notification
    } finally {
      setSaving(false)
    }
  }

  const activeFilterIsClothing =
    selectedCategory === 'clothing' || isClothingSlug(selectedCategory)
  const filterSubcategories = getSubcategoriesForDepartment(selectedCategory)
  const modalIsClothing = isClothingSlug(category)
  const modalSubcategories = getSubcategoriesForDepartment(category)
  const hasActiveFilter =
    searchTerm.trim() !== '' ||
    selectedCategory !== 'ALL' ||
    selectedSubcategory !== 'ALL' ||
    stockFilter !== 'ALL'

  return (
    <div className="space-y-6">
      {/* 1. Header Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-black text-slate-900 dark:text-white">
            Master Product Catalog &amp; Inventory Governance
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Platform-wide product registry, intelligent clothing categorization, multi-image studio, stock restock, and pricing controls
          </p>
        </div>

        <Button
          onClick={openAddModal}
          className="bg-[#EF233C] hover:bg-[#D90429] text-white text-xs px-4 py-2 h-auto rounded-xl font-bold shadow-sm shadow-red-500/20"
          leftIcon={<Plus size={14} />}
        >
          Add Master Product
        </Button>
      </div>

      {/* 2. Inventory Health Tiles */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <Card
          onClick={() => setStockFilter('ALL')}
          className={`p-4 border cursor-pointer transition-all ${
            stockFilter === 'ALL'
              ? 'border-[#EF233C] ring-1 ring-[#EF233C]'
              : 'border-slate-200 dark:border-slate-800 hover:border-slate-300'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
              Total Catalog SKUs
            </span>
            <div className="w-7 h-7 rounded-lg bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-200 flex items-center justify-center">
              <Package size={14} />
            </div>
          </div>
          <div className="text-2xl font-black text-slate-900 dark:text-white mt-2">
            {totalItems}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5 font-medium">Active master registry</div>
        </Card>

        <Card
          onClick={() => setStockFilter(stockFilter === 'HEALTHY' ? 'ALL' : 'HEALTHY')}
          className={`p-4 border cursor-pointer transition-all ${
            stockFilter === 'HEALTHY'
              ? 'border-emerald-500 ring-1 ring-emerald-500'
              : 'border-slate-200 dark:border-slate-800 hover:border-emerald-300'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
              Healthy Stock (&gt;15)
            </span>
            <div className="w-7 h-7 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600 flex items-center justify-center">
              <CheckCircle size={14} />
            </div>
          </div>
          <div className="text-2xl font-black text-emerald-600 mt-2">
            {healthyStock}
          </div>
          <div className="text-[11px] text-emerald-600 font-bold mt-0.5">Optimal inventory</div>
        </Card>

        <Card
          onClick={() => setStockFilter(stockFilter === 'LOW' ? 'ALL' : 'LOW')}
          className={`p-4 border cursor-pointer transition-all ${
            stockFilter === 'LOW'
              ? 'border-amber-500 ring-1 ring-amber-500'
              : 'border-slate-200 dark:border-slate-800 hover:border-amber-300'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
              Low Stock (≤15)
            </span>
            <div className="w-7 h-7 rounded-lg bg-amber-50 dark:bg-amber-950/40 text-amber-600 flex items-center justify-center">
              <AlertTriangle size={14} />
            </div>
          </div>
          <div className="text-2xl font-black text-amber-600 mt-2">
            {lowStock}
          </div>
          <div className="text-[11px] text-amber-600 font-bold mt-0.5">Restock recommended</div>
        </Card>

        <Card
          onClick={() => setStockFilter(stockFilter === 'OUT' ? 'ALL' : 'OUT')}
          className={`p-4 border cursor-pointer transition-all ${
            stockFilter === 'OUT'
              ? 'border-red-500 ring-1 ring-red-500'
              : 'border-slate-200 dark:border-slate-800 hover:border-red-300'
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-bold text-slate-500 uppercase tracking-wider">
              Out of Stock (0)
            </span>
            <div className="w-7 h-7 rounded-lg bg-red-50 dark:bg-red-950/40 text-red-600 flex items-center justify-center">
              <AlertTriangle size={14} />
            </div>
          </div>
          <div className="text-2xl font-black text-red-600 mt-2">
            {outOfStock}
          </div>
          <div className="text-[11px] text-red-600 font-bold mt-0.5">Requires immediate restock</div>
        </Card>
      </div>

      {/* 3. Main Catalog Table Card with 2-Step Clothing Filters */}
      <Card className="p-0 overflow-hidden border border-slate-200 dark:border-slate-800 shadow-xs">
        <div className="p-5 border-b border-slate-100 dark:border-slate-800 space-y-4">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div>
              <h2 className="text-base font-extrabold text-slate-900 dark:text-white">
                Catalog Items ({filteredProducts.length})
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Filter by department, select Men&apos;s or Women&apos;s Clothing to drill into Pants, Jackets, T-Shirts, Shirts, and more
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <select
                value={selectedCategory}
                onChange={(e) => setSelectedCategory(e.target.value)}
                aria-label="Filter by Department"
                className="px-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white font-semibold focus:outline-none focus:border-[#EF233C]"
              >
                <option value="ALL">All Departments</option>
                <option value="mens-clothing">Men&apos;s Clothing</option>
                <option value="womens-clothing">Women&apos;s Clothing</option>
                <option value="clothing">All Clothing (Men + Women)</option>
                {categories
                  .filter((c) => !isClothingSlug(c.slug))
                  .map((c) => (
                    <option key={c.id} value={c.slug}>
                      {c.name}
                    </option>
                  ))}
              </select>

              <div className="relative">
                <Search
                  size={14}
                  className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none"
                />
                <input
                  type="text"
                  placeholder="Search name, brand, or SKU..."
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:border-[#EF233C] w-56 sm:w-64"
                />
              </div>

              {hasActiveFilter && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchTerm('')
                    setSelectedCategory('ALL')
                    setSelectedSubcategory('ALL')
                    setStockFilter('ALL')
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-2 rounded-xl text-xs font-bold text-[#EF233C] bg-red-50 dark:bg-red-950/40 hover:bg-red-100 transition-colors"
                >
                  <RotateCcw size={12} /> Reset
                </button>
              )}
            </div>
          </div>

          {/* Step 2: Contextual Clothing Subcategory Pills when Clothing / Men's / Women's is chosen */}
          {activeFilterIsClothing && (
            <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider flex items-center gap-1 mr-1">
                <Layers size={12} className="text-[#EF233C]" />
                Subcategory:
              </span>
              <button
                type="button"
                onClick={() => setSelectedSubcategory('ALL')}
                className={`px-3 py-1 rounded-full text-[11px] font-bold border transition-all ${
                  selectedSubcategory === 'ALL'
                    ? 'bg-[#EF233C] text-white border-[#EF233C]'
                    : 'bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]/50'
                }`}
              >
                All
              </button>
              {filterSubcategories.map((sub) => (
                <button
                  key={sub}
                  type="button"
                  onClick={() => setSelectedSubcategory(sub)}
                  className={`px-3 py-1 rounded-full text-[11px] font-bold border transition-all ${
                    selectedSubcategory === sub
                      ? 'bg-[#EF233C] text-white border-[#EF233C]'
                      : 'bg-slate-50 dark:bg-slate-800 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:border-[#EF233C]/50'
                  }`}
                >
                  {sub}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/70 dark:bg-slate-800/40 uppercase text-[10px] font-bold text-slate-400 tracking-wider border-b border-slate-100 dark:border-slate-800">
              <tr>
                <th className="py-3 px-5">PRODUCT</th>
                <th className="py-3 px-4">DEPARTMENT &amp; TYPE</th>
                <th className="py-3 px-4">PRICE</th>
                <th className="py-3 px-4">STOCK LEVEL</th>
                <th className="py-3 px-4">QUICK RESTOCK</th>
                <th className="py-3 px-4">STATUS</th>
                <th className="py-3 px-5 text-right">ACTIONS</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {paginatedProducts.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-500 dark:text-slate-400">
                    No catalog products match your active filters.
                  </td>
                </tr>
              ) : (
                paginatedProducts.map((p) => {
                  const s = p.stock || 0
                  const deptLabel =
                    categories.find((c) => c.slug === p.category)?.name ||
                    p.categoryObj?.name ||
                    p.category
                  return (
                    <tr
                      key={p.id}
                      className="hover:bg-slate-50/50 dark:hover:bg-slate-800/30 transition-colors"
                    >
                      <td className="py-3.5 px-5">
                        <div className="flex items-center gap-3">
                          <img
                            src={p.image}
                            alt={p.name}
                            className="w-10 h-10 rounded-lg object-contain bg-white p-0.5 shrink-0 border border-slate-200 dark:border-slate-700"
                          />
                          <div className="min-w-0 max-w-xs">
                            <div className="font-bold text-slate-900 dark:text-white line-clamp-1">
                              {p.name}
                            </div>
                            <div className="text-[10px] text-slate-400 font-mono">
                              {p.brand ? `${p.brand} • ` : ''}SKU: {p.slug.slice(0, 18)}
                            </div>
                          </div>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <div className="flex flex-col items-start gap-1">
                          <span className="font-bold text-slate-700 dark:text-slate-200">
                            {deptLabel}
                          </span>
                          {p.subcategory && (
                            <span className="inline-block px-2 py-0.5 rounded-md text-[10px] font-bold bg-red-50 dark:bg-red-950/40 text-[#EF233C]">
                              {p.subcategory}
                            </span>
                          )}
                        </div>
                      </td>

                      <td className="py-3.5 px-4 font-black text-slate-900 dark:text-white whitespace-nowrap">
                        <div>{formatCurrency(p.price)}</div>
                        {p.originalPrice && p.originalPrice > p.price && (
                          <div className="text-[10px] text-slate-400 line-through font-normal">
                            {formatCurrency(p.originalPrice)}
                          </div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <span
                          className={`inline-flex items-center gap-1 font-mono font-bold px-2 py-0.5 rounded text-[11px] ${
                            s <= 0
                              ? 'bg-red-50 text-red-600 dark:bg-red-950/40'
                              : s <= 15
                              ? 'bg-amber-50 text-amber-600 dark:bg-amber-950/40'
                              : 'bg-emerald-50 text-emerald-600 dark:bg-emerald-950/40'
                          }`}
                        >
                          {s} units
                        </span>
                      </td>

                      <td className="py-3.5 px-4 whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => updateStock(p.id, s + 10)}
                            className="text-[10px] h-6 px-1.5 border-slate-300 dark:border-slate-700"
                            title="Add 10 units"
                          >
                            +10
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => updateStock(p.id, s + 25)}
                            className="text-[10px] h-6 px-1.5 border-emerald-500 text-emerald-600"
                            title="Add 25 units"
                          >
                            +25
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => updateStock(p.id, s + 50)}
                            className="text-[10px] h-6 px-1.5 border-blue-500 text-blue-600"
                            title="Add 50 units"
                          >
                            +50
                          </Button>
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <Badge variant={p.isPaused ? 'warning' : 'success'}>
                          {p.isPaused ? 'Paused' : 'Active'}
                        </Badge>
                      </td>

                      <td className="py-3.5 px-5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            onClick={() => toggleProductPause(p.id)}
                            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-slate-900 dark:hover:text-white hover:bg-slate-50 dark:hover:bg-slate-800"
                            title={p.isPaused ? 'Activate SKU' : 'Pause SKU'}
                          >
                            {p.isPaused ? <Play size={13} /> : <Pause size={13} />}
                          </button>
                          <button
                            onClick={() => openEditModal(p)}
                            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-[#EF233C] hover:border-[#EF233C]/40 hover:bg-red-50/40 dark:hover:bg-slate-800 transition-colors"
                            title="Edit Product"
                          >
                            <Edit2 size={13} />
                          </button>
                          <button
                            onClick={() => setProductToDelete(p)}
                            className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-red-600 hover:border-red-200 transition-colors"
                            title="Delete Product"
                          >
                            <Trash2 size={13} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="p-4 border-t border-slate-100 dark:border-slate-800">
          <PaginationControls
            currentPage={safePage}
            totalPages={totalPages}
            totalItems={filteredProducts.length}
            pageSize={PAGE_SIZE}
            itemLabel="catalog products"
            onPageChange={(nextPage) => {
              setPage(nextPage)
              window.scrollTo({ top: 0, behavior: 'smooth' })
            }}
          />
        </div>
      </Card>

      {/* 4. Redesigned Single-Scroll Two-Column Edit / Add Master Product Modal */}
      <Modal
        isOpen={isModalOpen}
        onClose={() => setIsModalOpen(false)}
        size="xl"
        title={editingProduct ? `Edit Master Product: ${editingProduct.name}` : 'Add New Master Product'}
        subtitle="Manage specifications, intelligent clothing classification, pricing, stock, and product imagery."
      >
        <form onSubmit={handleSubmit} className="space-y-6 text-xs">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Column: Specifications, Pricing, Hierarchical Department & Brand */}
            <div className="lg:col-span-7 space-y-4">
              <div>
                <Label required>Product Title</Label>
                <Input
                  type="text"
                  required
                  placeholder="e.g. METRONAUT Flared Men Black Lycra Blend Trousers"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>

              {/* Balanced 4-Column Pricing & Inventory Grid (single-line labels) */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 items-end">
                <div>
                  <Label required className="whitespace-nowrap">Price (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    required
                    value={price}
                    onChange={(e) => setPrice(e.target.value)}
                  />
                </div>
                <div>
                  <Label className="whitespace-nowrap">MRP (₹)</Label>
                  <Input
                    type="number"
                    step="0.01"
                    placeholder="e.g. 2499"
                    value={originalPrice}
                    onChange={(e) => setOriginalPrice(e.target.value)}
                  />
                </div>
                <div>
                  <Label required className="whitespace-nowrap">Stock Units</Label>
                  <Input
                    type="number"
                    required
                    value={stock}
                    onChange={(e) => setStock(e.target.value)}
                  />
                </div>
                <div>
                  <Label className="whitespace-nowrap">Badge</Label>
                  <Input
                    type="text"
                    placeholder="e.g. -20%"
                    value={badge}
                    onChange={(e) => setBadge(e.target.value)}
                  />
                </div>
              </div>

              {/* Intelligent Department + Clothing Subcategory Card */}
              <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-extrabold uppercase tracking-wider text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                    <Layers size={13} className="text-[#EF233C]" />
                    Category &amp; Clothing Classification
                  </span>
                  <button
                    type="button"
                    onClick={handleAiAutoDetect}
                    disabled={detectingAi || !name.trim()}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-[11px] font-bold bg-slate-900 dark:bg-slate-800 hover:bg-[#EF233C] text-white transition-colors disabled:opacity-50"
                  >
                    {detectingAi ? (
                      <Loader2 size={12} className="animate-spin" />
                    ) : (
                      <Sparkles size={12} className="text-amber-400" />
                    )}
                    {detectingAi ? 'Analyzing...' : 'AI Auto-Detect'}
                  </button>
                </div>

                {aiSuggestionNote && (
                  <p className="text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-900/50 px-2.5 py-1.5 rounded-lg">
                    {aiSuggestionNote}
                  </p>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <Label required>Department</Label>
                    <select
                      value={category}
                      onChange={(e) => setCategory(e.target.value)}
                      className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white font-semibold focus:outline-none focus:border-[#EF233C]"
                    >
                      {categories.map((c) => (
                        <option key={c.id} value={c.slug}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {modalIsClothing ? (
                    <div>
                      <Label>Clothing Subcategory</Label>
                      <select
                        value={subcategory}
                        onChange={(e) => setSubcategory(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white font-semibold focus:outline-none focus:border-[#EF233C]"
                      >
                        <option value="">Select Subcategory...</option>
                        {modalSubcategories.map((sub) => (
                          <option key={sub} value={sub}>
                            {sub}
                          </option>
                        ))}
                      </select>
                    </div>
                  ) : (
                    <div>
                      <Label>Brand / Manufacturer</Label>
                      <Input
                        type="text"
                        placeholder="e.g. Apple, Sony, Samsung"
                        value={brand}
                        onChange={(e) => setBrand(e.target.value)}
                      />
                    </div>
                  )}
                </div>

                {modalIsClothing && (
                  <div>
                    <Label>Brand / Label</Label>
                    <Input
                      type="text"
                      placeholder="e.g. METRONAUT, Ben Martin, Comfort Lady"
                      value={brand}
                      onChange={(e) => setBrand(e.target.value)}
                    />
                  </div>
                )}
              </div>

              <div>
                <Label>Product Description</Label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Detailed material specifications, fit, care details..."
                  className="w-full px-3 py-2 text-xs rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-white focus:outline-none focus:border-[#EF233C]"
                />
              </div>
            </div>

            {/* Right Column: Clean Visual Preview & Multiple Image Gallery Studio */}
            <div className="lg:col-span-5 space-y-3">
              <div className="p-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <Label className="text-slate-900 dark:text-white font-bold mb-0">
                      Product Images
                    </Label>
                    <p className="text-[11px] text-slate-400">
                      Click any image to set Primary Cover
                    </p>
                  </div>
                  <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#EF233C] hover:bg-[#D90429] text-white font-bold text-[11px] shadow-xs whitespace-nowrap shrink-0">
                    <Upload size={12} />
                    <span>{isUploading ? 'Uploading...' : 'Upload'}</span>
                    <input
                      type="file"
                      multiple
                      accept="image/*"
                      className="hidden"
                      onChange={handleMultipleImageUpload}
                      disabled={isUploading}
                    />
                  </label>
                </div>

                {/* Primary Cover Preview */}
                <div className="aspect-square max-h-48 w-full rounded-xl bg-white dark:bg-slate-950 border border-slate-200 dark:border-slate-800 flex items-center justify-center p-3 overflow-hidden relative">
                  {primaryImage || galleryImages[0] ? (
                    <img
                      src={primaryImage || galleryImages[0]}
                      alt={name || 'Product cover'}
                      className="max-h-full max-w-full object-contain"
                    />
                  ) : (
                    <span className="text-[11px] text-slate-400">No product image selected</span>
                  )}
                  {(primaryImage || galleryImages[0]) && (
                    <span className="absolute top-2 left-2 bg-[#EF233C] text-white px-2 py-0.5 rounded-md text-[10px] font-bold inline-flex items-center gap-1 shadow-xs">
                      <Star size={9} fill="white" /> Primary
                    </span>
                  )}
                </div>

                {uploadMessage && (
                  <p className="text-[11px] font-semibold text-emerald-600 dark:text-emerald-400">
                    {uploadMessage}
                  </p>
                )}

                {galleryImages.length > 0 && (
                  <div className="grid grid-cols-4 gap-2">
                    {galleryImages.map((img, idx) => {
                      const isPrimary = primaryImage === img
                      return (
                        <div
                          key={idx}
                          onClick={() => setPrimaryImage(img)}
                          className={`relative group rounded-lg overflow-hidden border-2 cursor-pointer aspect-square bg-white dark:bg-slate-800 flex items-center justify-center p-1 transition-all ${
                            isPrimary
                              ? 'border-[#EF233C] ring-2 ring-red-200 dark:ring-red-950'
                              : 'border-slate-200 dark:border-slate-700 hover:border-slate-400'
                          }`}
                        >
                          <img src={img} alt={`Gallery ${idx}`} className="max-h-full max-w-full object-contain" />
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              removeGalleryImage(idx)
                            }}
                            className="absolute top-1 right-1 bg-black/70 hover:bg-red-600 text-white rounded p-0.5 opacity-0 group-hover:opacity-100 transition-opacity"
                            title="Remove image"
                          >
                            <X size={10} />
                          </button>
                        </div>
                      )
                    })}
                  </div>
                )}

                {/* Manual URL Adder */}
                <div className="flex items-center gap-2 pt-1">
                  <Input
                    type="text"
                    placeholder="Paste image URL..."
                    value={manualImageUrl}
                    onChange={(e) => setManualImageUrl(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        addManualImage()
                      }
                    }}
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={addManualImage}
                    disabled={!manualImageUrl.trim()}
                    className="shrink-0 whitespace-nowrap"
                  >
                    Add URL
                  </Button>
                </div>
              </div>
            </div>
          </div>

          {/* Sticky Clean Footer Buttons */}
          <div className="sticky -bottom-6 bg-white/95 dark:bg-slate-900/95 backdrop-blur-xs py-3 px-1 border-t border-slate-100 dark:border-slate-800 flex items-center justify-end gap-2.5">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsModalOpen(false)}
              disabled={saving}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              isLoading={saving}
              className="bg-[#EF233C] hover:bg-[#D90429] text-white font-bold px-5"
            >
              {editingProduct ? 'Save Changes' : 'Create Master Product'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Delete Product Confirmation Modal */}
      {productToDelete && (
        <Modal
          isOpen={Boolean(productToDelete)}
          onClose={() => setProductToDelete(null)}
          title={`Delete Product: ${productToDelete.name}`}
          subtitle="Are you sure you want to permanently delete this product from the master catalog?"
        >
          <div className="space-y-4 text-xs">
            <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 flex items-start gap-3">
              <AlertTriangle className="text-red-600 shrink-0 mt-0.5" size={18} />
              <div>
                <p className="font-bold text-red-900 dark:text-red-200 mb-1">
                  Catalog Removal Warning
                </p>
                <p className="text-red-800 dark:text-red-300">
                  Deleting product <strong>{productToDelete.name}</strong> will remove it from all storefront categories, customer wishlists, and search results.
                </p>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setProductToDelete(null)}
              >
                Cancel
              </Button>
              <Button
                type="button"
                variant="danger"
                onClick={async () => {
                  await deleteProduct(productToDelete.id)
                  setProductToDelete(null)
                }}
                className="bg-red-600 hover:bg-red-700 text-white"
              >
                Delete Product Permanently
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

export default AdminProductsPage
