import React from 'react'
import { Link } from 'react-router-dom'
import { Heart, ShoppingBag, Sparkles, Star } from 'lucide-react'
import { PreferredCategoryItem, Product, RecommendedProductItem } from '../../types'
import { useCart } from '../../hooks/useCart'
import { useStore } from '../../hooks/useStore'
import { formatCurrency } from '../../functionality/formatters'
import { recommendationsApi } from '../../api/baseApi'

interface RecommendationSectionProps {
  title: string
  subtitle?: string
  items: RecommendedProductItem[]
  loading?: boolean
  badgeLabel?: string
  preferredCategories?: PreferredCategoryItem[]
  showReason?: boolean
}

const toCartProduct = (item: RecommendedProductItem): Product => ({
  id: String(item.id),
  rawId: item.id,
  name: item.name,
  slug: item.slug,
  description: item.description || '',
  price: Number(item.price),
  originalPrice: item.original_price ? Number(item.original_price) : undefined,
  image: item.image_url || '',
  image_url: item.image_url || '',
  category: item.category_slug || 'general',
  category_id: item.category_id,
  brand: item.brand || undefined,
  badge: item.badge || undefined,
  stock: item.stock,
  rating: Number(item.rating || 4.5),
  reviewsCount: item.reviews_count || 0,
  isFeatured: item.is_featured,
  is_active: item.is_active,
})

export const RecommendationSection: React.FC<RecommendationSectionProps> = ({
  title,
  subtitle,
  items,
  loading = false,
  badgeLabel = 'AI Powered',
  preferredCategories,
  showReason = true,
}) => {
  const { addToCart } = useCart()
  const { toggleWishlist, isWishlisted } = useStore()

  if (!loading && (!items || items.length === 0)) {
    return null
  }

  return (
    <section className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wider text-[#EF233C] mb-1">
            <Sparkles size={13} />
            <span>{badgeLabel}</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-black text-slate-900 dark:text-white tracking-tight">
            {title}
          </h2>
          {subtitle && (
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{subtitle}</p>
          )}
        </div>

        {preferredCategories && preferredCategories.length > 0 && (
          <div className="flex items-center gap-1.5 flex-wrap">
            <span className="text-[11px] font-bold text-slate-400 mr-1">Top Interests:</span>
            {preferredCategories.map((cat) => (
              <Link
                key={cat.id}
                to={`/shop?category=${cat.slug}`}
                className="px-2.5 py-1 rounded-full text-[11px] font-bold bg-red-50 dark:bg-red-950/40 text-[#EF233C] border border-red-100 dark:border-red-900/50 hover:bg-[#EF233C] hover:text-white transition-colors"
              >
                {cat.name}
              </Link>
            ))}
          </div>
        )}
      </div>

      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {[1, 2, 3, 4].map((n) => (
            <div
              key={n}
              className="h-80 rounded-2xl bg-slate-100 dark:bg-slate-800/60 animate-pulse border border-slate-200 dark:border-slate-800"
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {items.map((item) => {
            const productObj = toCartProduct(item)
            const fav = isWishlisted(productObj.id)
            const priceNum = Number(item.price)
            const origPriceNum = item.original_price ? Number(item.original_price) : null

            return (
              <div
                key={`${item.recommendation_type}-${item.id}`}
                className="group bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-xs hover:shadow-lg transition-all duration-200 flex flex-col"
              >
                {/* Product Image */}
                <div className="relative aspect-square bg-slate-50 dark:bg-slate-800/50 overflow-hidden">
                  <Link
                    to={`/product/${item.slug}`}
                    onClick={() => recommendationsApi.trackInteraction(item.id, 'CLICK')}
                    className="block w-full h-full"
                  >
                    <img
                      src={item.image_url || 'https://placehold.co/400x400?text=CloudCart'}
                      alt={item.name}
                      className="w-full h-full object-contain p-3 group-hover:scale-105 transition-transform duration-300"
                      loading="lazy"
                    />
                  </Link>

                  <button
                    onClick={() => toggleWishlist(productObj)}
                    aria-label="Toggle wishlist"
                    className={`absolute top-3 right-3 w-8 h-8 rounded-full flex items-center justify-center shadow-sm transition-colors ${
                      fav
                        ? 'bg-[#EF233C] text-white'
                        : 'bg-white/90 dark:bg-slate-900/90 text-slate-600 dark:text-slate-300 hover:text-[#EF233C]'
                    }`}
                  >
                    <Heart size={15} fill={fav ? 'currentColor' : 'none'} />
                  </button>

                  {item.badge && (
                    <span className="absolute top-3 left-3 px-2 py-0.5 rounded-md bg-[#EF233C] text-white text-[10px] font-extrabold uppercase tracking-wider shadow-xs">
                      {item.badge}
                    </span>
                  )}
                </div>

                {/* Card Body */}
                <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-extrabold uppercase tracking-wider text-slate-400 truncate">
                        {item.category_name || item.brand || 'Hardware'}
                      </span>
                      <div className="flex items-center gap-1 text-[11px] font-bold text-slate-600 dark:text-slate-300 shrink-0">
                        <Star size={12} className="text-amber-400" fill="currentColor" />
                        <span>{Number(item.rating || 4.5).toFixed(1)}</span>
                      </div>
                    </div>

                    <Link
                      to={`/product/${item.slug}`}
                      onClick={() => recommendationsApi.trackInteraction(item.id, 'CLICK')}
                      className="block text-sm font-bold text-slate-900 dark:text-white line-clamp-2 hover:text-[#EF233C] transition-colors leading-snug"
                    >
                      {item.name}
                    </Link>

                    {showReason && item.reason && (
                      <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-[10px] font-semibold text-slate-600 dark:text-slate-300 line-clamp-1">
                        <Sparkles size={10} className="text-[#EF233C] shrink-0" />
                        <span className="truncate">{item.reason}</span>
                      </div>
                    )}
                  </div>

                  {/* Price & Add Button */}
                  <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
                    <div>
                      <div className="text-base font-black text-slate-900 dark:text-white">
                        {formatCurrency(priceNum)}
                      </div>
                      {origPriceNum && origPriceNum > priceNum && (
                        <div className="text-[11px] text-slate-400 line-through">
                          {formatCurrency(origPriceNum)}
                        </div>
                      )}
                    </div>

                    <button
                      onClick={() => addToCart(productObj, 1)}
                      disabled={item.stock <= 0}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#EF233C] hover:bg-[#D90429] disabled:opacity-50 text-white text-xs font-bold transition-colors shadow-xs"
                    >
                      <ShoppingBag size={13} />
                      <span>{item.stock > 0 ? 'Add' : 'Out'}</span>
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
