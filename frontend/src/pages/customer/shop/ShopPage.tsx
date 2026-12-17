import React, { useState, useMemo, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Search, ShoppingBag, Heart, Layers } from 'lucide-react'
import { useStore } from '../../../hooks/useStore'
import { formatCurrency } from '../../../functionality/formatters'
import { Card } from '../../../components/ui/Card'
import { Button } from '../../../components/ui/Button'
import { Input } from '../../../components/ui/Input'
import { Badge } from '../../../components/ui/Badge'
import { PaginationControls } from '../../../components/ui/PaginationControls'
import { RecommendedProductItem } from '../../../types'
import { recommendationsApi } from '../../../api/baseApi'
import { RecommendationSection } from '../../../components/recommendations/RecommendationSection'
import { matchesSearchQuery } from '../../../utils/search'
import { useCart } from '../../../hooks/useCart'
import {
  isClothingSlug,
  getSubcategoriesForDepartment,
} from '../../../constants/clothingCategories'

export const ShopPage: React.FC = () => {
  const { products, categories, toggleWishlist, isWishlisted } = useStore()
  const { addToCart } = useCart()
  const [searchParams, setSearchParams] = useSearchParams()

  const currentCategory = searchParams.get('category') || 'all'
  const currentSubcategory = searchParams.get('sub') || 'all'
  const currentSearch = searchParams.get('q') || ''
  const [searchQuery, setSearchQuery] = useState(currentSearch)
  const [sortBy, setSortBy] = useState<'featured' | 'price-asc' | 'price-desc' | 'rating'>('featured')
  const [inStockOnly, setInStockOnly] = useState(false)
  const [forYouItems, setForYouItems] = useState<RecommendedProductItem[]>([])
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 16

  useEffect(() => {
    setSearchQuery(currentSearch)
    setPage(1)
  }, [currentSearch, currentCategory, currentSubcategory])

  useEffect(() => {
    recommendationsApi.getForYou(12).then(setForYouItems).catch(() => {})
  }, [])

  // Only display categories that actually contain active products in the customer store
  const activeCategories = useMemo(() => {
    return categories.filter((cat) => {
      const count = products.filter((p) => {
        if (p.is_active === false || p.isPaused) return false
        const rawCat: any = (p as any).category
        const pCatSlug = typeof rawCat === 'string' ? rawCat : rawCat?.slug
        const pCatId = typeof rawCat === 'object' ? rawCat?.id : p.category_id
        if (cat.slug === 'clothing') {
          return isClothingSlug(pCatSlug)
        }
        return pCatSlug === cat.slug || pCatId === cat.id || String(pCatId) === String(cat.id)
      }).length
      return count > 0 || (typeof cat.product_count === 'number' && cat.product_count > 0)
    })
  }, [categories, products])

  const filteredProducts = useMemo(() => {
    const rawList = products
      .filter((p) => {
        if (p.is_active === false || p.isPaused) return false
        const rawCat: any = (p as any).category
        const pCatSlug = typeof rawCat === 'string' ? rawCat : rawCat?.slug
        const pCatId = typeof rawCat === 'object' ? rawCat?.id : p.category_id

        if (currentCategory !== 'all') {
          if (currentCategory === 'clothing') {
            if (!isClothingSlug(pCatSlug)) return false
          } else if (pCatSlug !== currentCategory && String(pCatId) !== currentCategory) {
            return false
          }
        }

        if (currentSubcategory !== 'all') {
          if ((p.subcategory || '').toLowerCase() !== currentSubcategory.toLowerCase()) {
            return false
          }
        }

        const activeQuery = (searchQuery || currentSearch).trim()
        if (activeQuery && !matchesSearchQuery(p, activeQuery)) {
          return false
        }
        if (inStockOnly && p.stock <= 0) return false
        return true
      })
      .sort((a, b) => {
        if (sortBy === 'price-asc') return a.price - b.price || Number(a.id) - Number(b.id)
        if (sortBy === 'price-desc') return b.price - a.price || Number(b.id) - Number(a.id)
        if (sortBy === 'rating') return b.rating - a.rating || Number(b.id) - Number(a.id)
        return 0
      })

    const seenIds = new Set<string>()
    const seenTitles = new Set<string>()
    return rawList.filter((p) => {
      const idKey = String(p.id)
      const titleKey = (p.name || '').trim().toLowerCase().replace(/\s+/g, ' ')
      if (seenIds.has(idKey) || (titleKey && seenTitles.has(titleKey))) return false
      seenIds.add(idKey)
      if (titleKey) seenTitles.add(titleKey)
      return true
    })
  }, [products, currentCategory, currentSubcategory, currentSearch, searchQuery, inStockOnly, sortBy])

  const totalPages = Math.max(1, Math.ceil(filteredProducts.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const paginatedProducts = useMemo(
    () => filteredProducts.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE),
    [filteredProducts, safePage]
  )

  const uniqueShopRecommendations = useMemo(() => {
    const shownIds = new Set(paginatedProducts.map((p) => String(p.id)))
    const shownNames = new Set(
      paginatedProducts.map((p) => (p.name || '').trim().toLowerCase().replace(/\s+/g, ' '))
    )
    const picked: RecommendedProductItem[] = []
    for (const item of forYouItems) {
      const idKey = String(item.id)
      const nameKey = (item.name || '').trim().toLowerCase().replace(/\s+/g, ' ')
      if (shownIds.has(idKey) || (nameKey && shownNames.has(nameKey))) continue
      shownIds.add(idKey)
      if (nameKey) shownNames.add(nameKey)
      picked.push(item)
      if (picked.length >= 4) break
    }
    return picked
  }, [paginatedProducts, forYouItems])

  const handleCategoryClick = (slug: string) => {
    const params = new URLSearchParams(searchParams)
    params.delete('sub')
    if (slug === 'all') {
      params.delete('category')
    } else {
      params.set('category', slug)
    }
    setSearchParams(params)
  }

  const handleSubcategoryClick = (sub: string) => {
    const params = new URLSearchParams(searchParams)
    if (sub === 'all') {
      params.delete('sub')
    } else {
      params.set('sub', sub)
    }
    setSearchParams(params)
  }

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    const params = new URLSearchParams(searchParams)
    if (searchQuery.trim()) {
      params.set('q', searchQuery.trim())
    } else {
      params.delete('q')
    }
    setSearchParams(params)
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Page Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-black text-slate-900 dark:text-white">
            Marketplace Catalog
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Showing {filteredProducts.length} verified products available for instant dispatch
          </p>
        </div>

        {/* Search & Sort Controls */}
        <div className="flex flex-wrap items-center gap-3">
          <form onSubmit={handleSearchSubmit} className="relative w-64">
            <Input
              type="text"
              placeholder="Search catalog..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              leftIcon={<Search size={16} />}
            />
          </form>

          <select
            value={sortBy}
            onChange={(e: any) => setSortBy(e.target.value)}
            className="px-3 py-2 text-xs font-bold rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-[#EF233C]"
          >
            <option value="featured">Featured First</option>
            <option value="price-asc">Price: Low to High</option>
            <option value="price-desc">Price: High to Low</option>
            <option value="rating">Highest Rated</option>
          </select>
        </div>
      </div>

      {/* Category Filter Pills */}
      <div className="flex flex-wrap items-center gap-2.5 pt-1">
        <button
          onClick={() => handleCategoryClick('all')}
          className={`px-4 py-2 rounded-full text-xs font-semibold border transition-all duration-200 ${
            currentCategory === 'all'
              ? 'bg-[#EF233C] text-white border-[#EF233C] shadow-sm shadow-red-500/20'
              : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200/80 dark:border-slate-800 hover:border-[#EF233C]/40 hover:text-[#EF233C] hover:bg-red-50/40 dark:hover:bg-slate-800/80 shadow-2xs'
          }`}
        >
          All Products ({products.length})
        </button>

        {activeCategories.map((cat) => (
          <button
            key={cat.id}
            onClick={() => handleCategoryClick(cat.slug)}
            className={`px-4 py-2 rounded-full text-xs font-semibold border transition-all duration-200 ${
              currentCategory === cat.slug
                ? 'bg-[#EF233C] text-white border-[#EF233C] shadow-sm shadow-red-500/20'
                : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200/80 dark:border-slate-800 hover:border-[#EF233C]/40 hover:text-[#EF233C] hover:bg-red-50/40 dark:hover:bg-slate-800/80 shadow-2xs'
            }`}
          >
            {cat.name}
          </button>
        ))}
      </div>

      {/* Step 2: Clothing Subcategories (Pants, Jackets, T-Shirts, Shirts, Hoodies, Dresses & Kurtis) */}
      {isClothingSlug(currentCategory) && (
        <div className="flex flex-wrap items-center gap-2 pt-1 pb-1">
          <span className="text-[11px] font-extrabold uppercase tracking-wider text-slate-400 flex items-center gap-1 mr-1">
            <Layers size={12} className="text-[#EF233C]" />
            Clothing Type:
          </span>
          <button
            type="button"
            onClick={() => handleSubcategoryClick('all')}
            className={`px-3 py-1.5 rounded-full text-[11px] font-bold border transition-all ${
              currentSubcategory === 'all'
                ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white'
                : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-800 hover:border-[#EF233C]'
            }`}
          >
            All
          </button>
          {getSubcategoriesForDepartment(currentCategory).map((sub) => (
            <button
              key={sub}
              type="button"
              onClick={() => handleSubcategoryClick(sub)}
              className={`px-3 py-1.5 rounded-full text-[11px] font-bold border transition-all ${
                currentSubcategory.toLowerCase() === sub.toLowerCase()
                  ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 border-slate-900 dark:border-white'
                  : 'bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 border-slate-200 dark:border-slate-800 hover:border-[#EF233C]'
              }`}
            >
              {sub}
            </button>
          ))}
        </div>
      )}

      {/* Products Grid */}
      {filteredProducts.length === 0 ? (
        <div className="py-16 text-center">
          <p className="text-base font-bold text-slate-700 dark:text-slate-300">
            No products match your criteria.
          </p>
          <p className="text-xs text-slate-400 mt-1">
            Try clearing your search query or choosing a different category filter.
          </p>
          <Button
            variant="outline"
            className="mt-4"
            onClick={() => {
              setSearchQuery('')
              setSearchParams({})
            }}
          >
            Reset Filters
          </Button>
        </div>
      ) : (
        <div className="space-y-8">
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-6">
            {paginatedProducts.map((prod) => {
            const favorite = isWishlisted(prod.id)
            return (
              <Card key={prod.id} hoverEffect className="flex flex-col justify-between">
                <div className="relative aspect-square overflow-hidden bg-slate-50 dark:bg-slate-800/50 p-3 flex items-center justify-center">
                  <a
                    href={`/product/${prod.slug}`}
                    onClick={() => recommendationsApi.trackInteraction(prod.rawId || prod.id, 'CLICK')}
                    className="w-full h-full flex items-center justify-center"
                  >
                    <img
                      src={prod.image}
                      alt={prod.name}
                      className="w-full h-full object-contain hover:scale-105 transition-transform duration-300"
                    />
                  </a>
                  {prod.badge && (
                    <Badge variant="primary" size="sm" className="absolute top-3 left-3">
                      {prod.badge}
                    </Badge>
                  )}
                  <button
                    onClick={() => toggleWishlist(prod)}
                    className="absolute top-3 right-3 p-1.5 rounded-full bg-white/80 dark:bg-slate-900/80 backdrop-blur-xs text-slate-700 dark:text-slate-200 hover:text-red-500 shadow-xs"
                    title={favorite ? 'Remove from wishlist' : 'Save to wishlist'}
                  >
                    <Heart
                      size={16}
                      fill={favorite ? '#EF233C' : 'none'}
                      color={favorite ? '#EF233C' : 'currentColor'}
                    />
                  </button>
                </div>

                <div className="p-4 flex-1 flex flex-col justify-between">
                  <div>
                    <div className="text-[10px] uppercase font-bold text-slate-400">
                      {prod.brand || prod.category}
                    </div>
                    <a
                      href={`/product/${prod.slug}`}
                      className="text-sm font-bold text-slate-900 dark:text-white hover:text-[#EF233C] line-clamp-2 mt-1"
                    >
                      {prod.name}
                    </a>
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between">
                    <div>
                      <div className="text-base font-black text-slate-900 dark:text-white">
                        {formatCurrency(prod.price)}
                      </div>
                      {prod.originalPrice && (
                        <div className="text-xs text-slate-400 line-through">
                          {formatCurrency(prod.originalPrice)}
                        </div>
                      )}
                    </div>

                    <Button
                      size="sm"
                      onClick={() => addToCart(prod, 1)}
                      leftIcon={<ShoppingBag size={14} />}
                    >
                      Add
                    </Button>
                  </div>
                </div>
              </Card>
            )
          })}
          </div>
          <PaginationControls
            currentPage={safePage}
            totalPages={totalPages}
            totalItems={filteredProducts.length}
            pageSize={PAGE_SIZE}
            itemLabel="products"
            onPageChange={(nextPage) => {
              setPage(nextPage)
              window.scrollTo({ top: 0, behavior: 'smooth' })
            }}
          />
        </div>
      )}

      {uniqueShopRecommendations.length > 0 && (
        <div className="pt-8 border-t border-slate-200 dark:border-slate-800">
          <RecommendationSection
            title="Recommended For You"
            subtitle="Smart picks based on your browsing and category preferences"
            badgeLabel="AI Recommendations"
            items={uniqueShopRecommendations}
          />
        </div>
      )}
    </div>
  )
}

export default ShopPage
