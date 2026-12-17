import React, { useState, useMemo, useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  ShoppingCart,
  Heart,
  ChevronLeft,
  ChevronRight,
  Sparkles,
  Truck,
  ShieldCheck,
  RotateCcw,
  Headphones,
  Star,
  Play,
  Zap,
} from 'lucide-react'
import { useStore } from '../../../hooks/useStore'
import { useCart } from '../../../hooks/useCart'
import { formatCurrency } from '../../../functionality/formatters'
import { PATHS } from '../../../routes/routes'
import { recommendationsApi } from '../../../api/baseApi'
import { PreferredCategoryItem, RecommendedProductItem } from '../../../types'
import { RecommendationSection } from '../../../components/recommendations/RecommendationSection'

const CATEGORY_FALLBACK_IMAGES: Record<string, string> = {
  mobiles: '/assets/exact/cat_mobiles.png',
  laptops: '/assets/exact/cat_laptops.png',
  headphones: '/assets/exact/cat_headphones.png',
  earbuds: '/assets/exact/cat_earbuds.png',
  smartwatches: '/assets/exact/cat_smartwatches.png',
  accessories: '/assets/exact/cat_accessories.png',
}

export const HomePage: React.FC = () => {
  const { products, categories, toggleWishlist, isWishlisted, loading } = useStore()
  const { addToCart } = useCart()

  const [currentHeroSlide, setCurrentHeroSlide] = useState(0)
  const [featuredPage, setFeaturedPage] = useState(0)
  const [forYouItems, setForYouItems] = useState<RecommendedProductItem[]>([])
  const [interestItems, setInterestItems] = useState<RecommendedProductItem[]>([])
  const [preferredCats, setPreferredCats] = useState<PreferredCategoryItem[]>([])
  const [recentItems, setRecentItems] = useState<RecommendedProductItem[]>([])
  const [recsLoading, setRecsLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setRecsLoading(true)
    Promise.all([
      recommendationsApi.getForYou(12).catch(() => []),
      recommendationsApi.getBasedOnInterests(12).catch(() => ({ preferred_categories: [], recommendations: [] })),
      recommendationsApi.getBrowsingHistory(12).catch(() => []),
    ])
      .then(([forYou, interests, history]) => {
        if (cancelled) return
        setForYouItems(forYou || [])
        setInterestItems(interests.recommendations || [])
        setPreferredCats(interests.preferred_categories || [])
        setRecentItems(
          (history || []).map((h) => ({
            ...h,
            reviews_count: 0,
            is_featured: false,
            is_active: true,
            score: 1,
            reason: 'Recently viewed by you',
            recommendation_type: 'BROWSING_HISTORY',
          }))
        )
      })
      .finally(() => {
        if (!cancelled) setRecsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  // Only display categories that actually contain active products
  const activeCategories = useMemo(() => {
    return categories.filter((cat) => {
      const count = products.filter((p) => {
        if (p.is_active === false || p.isPaused) return false
        const rawCat: any = (p as any).category
        const pCatSlug = typeof rawCat === 'string' ? rawCat : rawCat?.slug
        const pCatId = typeof rawCat === 'object' ? rawCat?.id : p.category_id
        return pCatSlug === cat.slug || pCatId === cat.id || String(pCatId) === String(cat.id)
      }).length
      return count > 0 || (typeof cat.product_count === 'number' && cat.product_count > 0)
    })
  }, [categories, products])

  const priorityCategorySlugs = ['mobiles', 'laptops', 'headphones', 'earbuds', 'smartwatches', 'accessories']
  const departmentCategories = [...activeCategories]
    .filter((c) => priorityCategorySlugs.includes(c.slug))
    .sort((a, b) => priorityCategorySlugs.indexOf(a.slug) - priorityCategorySlugs.indexOf(b.slug))

  const displayCategories =
    departmentCategories.length >= 4 ? departmentCategories : activeCategories.slice(0, 6)

  const priorityProductSlugs = [
    'iphone-16-pro',
    'sony-wh-1000xm5-wireless-headphones',
    'macbook-air-m2',
    'samsung-galaxy-buds2-pro',
  ]
  const featuredList = [...products]
    .filter((p) => p.is_active !== false && !p.isPaused && (p.isFeatured || priorityProductSlugs.includes(p.slug)))
    .sort((a, b) => {
      const aIdx = priorityProductSlugs.indexOf(a.slug)
      const bIdx = priorityProductSlugs.indexOf(b.slug)
      if (aIdx !== -1 && bIdx !== -1) return aIdx - bIdx
      if (aIdx !== -1) return -1
      if (bIdx !== -1) return 1
      return 0
    })

  const featuredSlice = featuredList.slice(featuredPage * 4, featuredPage * 4 + 4)

  // Ensure a product NEVER appears more than once anywhere on the HomePage
  const { visibleForYou, visibleInterests, visibleRecent } = useMemo(() => {
    const normTitle = (n?: string) => (n || '').trim().toLowerCase().replace(/\s+/g, ' ')
    const pageSeenIds = new Set<string>(featuredSlice.map((p) => String(p.id)))
    const pageSeenTitles = new Set<string>(featuredSlice.map((p) => normTitle(p.name)).filter(Boolean))

    const takeUnique = (list: RecommendedProductItem[], maxCount = 4): RecommendedProductItem[] => {
      const picked: RecommendedProductItem[] = []
      for (const item of list) {
        const idKey = String(item.id)
        const titleKey = normTitle(item.name)
        if (pageSeenIds.has(idKey) || (titleKey && pageSeenTitles.has(titleKey))) continue
        pageSeenIds.add(idKey)
        if (titleKey) pageSeenTitles.add(titleKey)
        picked.push(item)
        if (picked.length >= maxCount) break
      }
      return picked
    }

    const vForYou = takeUnique(forYouItems, 4)
    const vInterests = takeUnique(interestItems, 4)
    const vRecent = takeUnique(recentItems, 4)
    return { visibleForYou: vForYou, visibleInterests: vInterests, visibleRecent: vRecent }
  }, [featuredSlice, forYouItems, interestItems, recentItems])

  const heroSlides = [
    {
      badgeLeft: 'Your Smart Shopping Partner',
      badgeRight: 'Best Deals',
      title1: 'Smart Tech.',
      title2: 'Better Life.',
      desc: 'Discover the latest gadgets, electronics and more with unbeatable prices and amazing deals.',
      image: '/assets/custom/hero_podium.jpg',
      ctaText: 'Shop Now',
      ctaLink: PATHS.SHOP,
    },
    {
      badgeLeft: 'Creator Powerhouse',
      badgeRight: 'Pro Series',
      title1: 'Ultra Speed.',
      title2: 'Pure Power.',
      desc: 'Upgrade your workspace with Apple M-series notebooks, pro-grade displays, and high-speed performance.',
      image: '/assets/custom/promo_laptop.jpg',
      ctaText: 'Explore Laptops',
      ctaLink: '/shop?category=laptops',
    },
    {
      badgeLeft: 'Studio Acoustic Series',
      badgeRight: 'Hi-Res Audio',
      title1: 'Pure Sound.',
      title2: 'Zero Noise.',
      desc: 'Experience industry-leading Active Noise Cancellation headphones and crystal-clear spatial audio.',
      image: '/assets/custom/promo_headphones.jpg',
      ctaText: 'Shop Audio',
      ctaLink: '/shop?category=headphones',
    },
  ]

  const activeHero = heroSlides[currentHeroSlide]

  const handleNextHero = () => setCurrentHeroSlide((prev) => (prev + 1) % heroSlides.length)
  const handlePrevHero = () => setCurrentHeroSlide((prev) => (prev - 1 + heroSlides.length) % heroSlides.length)

  const handleNextFeatured = () => {
    if ((featuredPage + 1) * 4 < featuredList.length) {
      setFeaturedPage((prev) => prev + 1)
    } else {
      setFeaturedPage(0)
    }
  }

  const handlePrevFeatured = () => {
    if (featuredPage > 0) {
      setFeaturedPage((prev) => prev - 1)
    } else {
      setFeaturedPage(Math.max(0, Math.ceil(featuredList.length / 4) - 1))
    }
  }

  return (
    <div className="flex-1 flex flex-col justify-between bg-[#F8FAFC] dark:bg-slate-950">
      <div className="space-y-12 sm:space-y-16">
        {/* ========================================================
            1. PREMIUM HERO BANNER SECTION (Balanced Studio Showcase)
        ======================================================== */}
        <section className="relative overflow-hidden bg-[#080204] text-white">
          {/* Rich Left Crimson & Ambient Stage Lighting */}
          <div
            className="absolute inset-0 pointer-events-none"
            style={{
              background:
                'radial-gradient(circle at 12% 35%, rgba(168, 12, 34, 0.72) 0%, rgba(72, 6, 18, 0.34) 38%, rgba(8, 2, 4, 0.98) 76%)',
            }}
          />
          <div
            className="hidden lg:block absolute inset-y-0 right-0 w-1/2 pointer-events-none"
            style={{
              background:
                'radial-gradient(ellipse 75% 75% at 62% 52%, rgba(185, 16, 40, 0.28) 0%, transparent 72%)',
            }}
          />

          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-8 pb-12 sm:py-10 lg:py-12 relative z-10">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-8 items-center">
              {/* Left Text Column */}
              <div className="lg:col-span-6 space-y-4 sm:space-y-5 text-center lg:text-left">
                {/* Split Pill Badge: Your Smart Shopping Partner | Best Deals */}
                <div className="inline-flex flex-wrap items-center justify-center rounded-full bg-white/[0.06] border border-white/15 backdrop-blur-md shadow-sm overflow-hidden text-[11px] sm:text-xs font-semibold">
                  <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-slate-200 border-r border-white/15">
                    <ShoppingCart size={13} className="text-[#EF233C] shrink-0" />
                    <span>{activeHero.badgeLeft}</span>
                  </span>
                  <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-white font-bold">
                    <Zap size={12} className="text-[#EF233C] shrink-0" fill="currentColor" />
                    <span>{activeHero.badgeRight}</span>
                  </span>
                </div>

                <h1 className="text-4xl sm:text-5xl lg:text-[54px] font-black tracking-tight leading-[1.04]">
                  {activeHero.title1} <br />
                  <span className="text-[#EF233C]">{activeHero.title2}</span>
                </h1>

                <p className="text-slate-300/95 text-sm sm:text-[15px] max-w-md mx-auto lg:mx-0 leading-relaxed">
                  {activeHero.desc}
                </p>

                {/* Primary Pill CTA + Secondary Explore Deals */}
                <div className="flex flex-wrap items-center justify-center lg:justify-start gap-3 pt-1">
                  <Link
                    to={activeHero.ctaLink}
                    className="inline-flex items-center gap-2 px-6 py-3 rounded-full bg-gradient-to-r from-[#FF2A45] to-[#D90429] hover:from-[#FF3D57] hover:to-[#B90322] text-white font-bold text-sm tracking-wide transition-all shadow-lg shadow-red-600/40 hover:scale-[1.03] active:scale-[0.98]"
                  >
                    <ShoppingCart size={16} />
                    <span>{activeHero.ctaText}</span>
                    <ArrowRight size={15} />
                  </Link>
                  <Link
                    to="/shop?deals=true"
                    className="inline-flex items-center gap-2 px-6 py-3 rounded-full border border-white/25 bg-black/35 hover:bg-white/15 text-white font-semibold text-sm backdrop-blur-md transition-all"
                  >
                    <Play size={12} className="fill-white" />
                    <span>Explore Deals</span>
                  </Link>
                </div>

                {/* Hero Mini Trust Strip & Compact Slide Switcher */}
                <div className="pt-2 flex flex-col sm:flex-row sm:items-center justify-center lg:justify-between gap-3 border-t border-white/10">
                  <div className="flex flex-wrap items-center justify-center lg:justify-start gap-x-4 gap-y-1.5 text-xs text-slate-200/90 font-medium pt-1">
                    <span className="inline-flex items-center gap-1.5">
                      <ShieldCheck size={14} className="text-slate-300 shrink-0" />
                      Secure Checkout
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <Truck size={14} className="text-slate-300 shrink-0" />
                      Fast Delivery
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <Headphones size={14} className="text-slate-300 shrink-0" />
                      24/7 Support
                    </span>
                  </div>

                  {/* Minimalist Slide Dots */}
                  <div className="flex items-center justify-center gap-1 pt-1">
                    <button
                      type="button"
                      onClick={handlePrevHero}
                      aria-label="Previous slide"
                      className="w-7 h-7 rounded-full border border-white/15 bg-white/5 hover:bg-[#EF233C] hover:border-[#EF233C] text-white flex items-center justify-center transition-colors"
                    >
                      <ChevronLeft size={14} />
                    </button>
                    {heroSlides.map((_, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => setCurrentHeroSlide(idx)}
                        aria-label={`Go to slide ${idx + 1}`}
                        className="p-1.5 flex items-center justify-center rounded-full hover:bg-white/10 transition-colors"
                      >
                        <span
                          className={`block transition-all duration-300 rounded-full h-1.5 ${
                            currentHeroSlide === idx
                              ? 'w-5 bg-[#EF233C]'
                              : 'w-1.5 bg-white/35 hover:bg-white/75'
                          }`}
                        />
                      </button>
                    ))}
                    <button
                      type="button"
                      onClick={handleNextHero}
                      aria-label="Next slide"
                      className="w-7 h-7 rounded-full border border-white/15 bg-white/5 hover:bg-[#EF233C] hover:border-[#EF233C] text-white flex items-center justify-center transition-colors"
                    >
                      <ChevronRight size={14} />
                    </button>
                  </div>
                </div>
              </div>

              {/* Medium-Sized Uncropped Studio Showcase Column (Responsive across all devices) */}
              <div className="lg:col-span-6 flex items-center justify-center lg:justify-end">
                <div
                  className="relative w-full max-w-[460px] lg:max-w-[520px] h-[230px] sm:h-[290px] lg:h-[325px] flex items-center justify-center overflow-hidden"
                  style={{
                    WebkitMaskImage:
                      'radial-gradient(ellipse 84% 80% at 50% 50%, black 52%, rgba(0,0,0,0.45) 78%, transparent 98%)',
                    maskImage:
                      'radial-gradient(ellipse 84% 80% at 50% 50%, black 52%, rgba(0,0,0,0.45) 78%, transparent 98%)',
                  }}
                >
                  <img
                    src={activeHero.image}
                    alt={`${activeHero.title1} ${activeHero.title2}`}
                    className="w-full h-full object-contain select-none pointer-events-none transition-all duration-500"
                  />
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ========================================================
            1.5 VALUE TRUST BAR
        ======================================================== */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 -mt-6 relative z-20">
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            {[
              { icon: Truck, title: 'Free Express Shipping', desc: 'Fast delivery on orders over ₹499' },
              { icon: ShieldCheck, title: '2-Year Official Warranty', desc: '100% genuine verified products' },
              { icon: RotateCcw, title: '30-Day Easy Returns', desc: 'Hassle-free doorstep pickup' },
              { icon: Headphones, title: '24/7 Priority Support', desc: 'Dedicated tech specialists' },
            ].map((perk) => (
              <div
                key={perk.title}
                className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 p-4 flex items-center gap-3.5 shadow-sm"
              >
                <div className="w-10 h-10 rounded-xl bg-red-50 dark:bg-red-950/50 text-[#EF233C] flex items-center justify-center shrink-0">
                  <perk.icon size={19} />
                </div>
                <div className="min-w-0">
                  <p className="text-xs sm:text-sm font-bold text-slate-900 dark:text-white truncate">
                    {perk.title}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                    {perk.desc}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* ========================================================
            2. SHOP BY DEPARTMENT
        ======================================================== */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
            <div>
              <span className="text-[11px] font-extrabold uppercase tracking-wider text-[#EF233C]">
                Curated Categories
              </span>
              <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900 dark:text-white mt-0.5">
                Shop by <span className="text-[#EF233C]">Department</span>
              </h2>
              <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1">
                Explore verified hardware departments ready for immediate dispatch
              </p>
            </div>

            <Link
              to={PATHS.SHOP}
              className="inline-flex items-center gap-1.5 self-start sm:self-auto px-4 py-2 rounded-full bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 border border-slate-200 dark:border-slate-800 text-xs font-bold hover:border-[#EF233C]/50 hover:text-[#EF233C] transition-colors shadow-2xs"
            >
              <span>View All Categories</span>
              <ArrowRight size={13} />
            </Link>
          </div>

          {loading && displayCategories.length === 0 ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
              {[...Array(6)].map((_, i) => (
                <div
                  key={i}
                  className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 p-4 flex flex-col items-center animate-pulse"
                >
                  <div className="w-full aspect-[4/3] bg-slate-100 dark:bg-slate-800 rounded-xl mb-3" />
                  <div className="w-20 h-3.5 bg-slate-200 dark:bg-slate-700 rounded mb-1.5" />
                  <div className="w-12 h-2.5 bg-slate-100 dark:bg-slate-800 rounded" />
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
              {displayCategories.map((cat) => {
                const imgSrc =
                  CATEGORY_FALLBACK_IMAGES[cat.slug] ||
                  cat.image ||
                  '/assets/exact/cat_mobiles.png'
                return (
                  <Link
                    key={cat.id || cat.slug}
                    to={`/shop?category=${cat.slug}`}
                    className="group bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 p-3.5 flex flex-col items-center text-center shadow-2xs hover:shadow-lg hover:border-[#EF233C]/40 transition-all duration-300"
                  >
                    <div className="w-full aspect-[4/3] rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3 mb-3 flex items-center justify-center overflow-hidden">
                      <img
                        src={imgSrc}
                        alt={cat.name}
                        className="w-full h-full object-contain group-hover:scale-108 transition-transform duration-300"
                      />
                    </div>
                    <h3 className="text-sm font-bold text-slate-900 dark:text-white group-hover:text-[#EF233C] transition-colors">
                      {cat.name}
                    </h3>
                    <span className="text-[11px] font-semibold text-slate-400 group-hover:text-[#EF233C] inline-flex items-center gap-1 mt-0.5 transition-colors">
                      Explore <ArrowRight size={11} />
                    </span>
                  </Link>
                )
              })}
            </div>
          )}
        </section>

        {/* ========================================================
            3. FEATURED PRODUCTS SECTION
        ======================================================== */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between gap-4 mb-6">
            <div>
              <span className="text-[11px] font-extrabold uppercase tracking-wider text-[#EF233C]">
                Best Sellers
              </span>
              <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900 dark:text-white mt-0.5">
                Featured <span className="text-[#EF233C]">Products</span>
              </h2>
              <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1">
                Our most popular flagship electronics, loved by Cloud Cart customers
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={handlePrevFeatured}
                aria-label="Previous featured products"
                className="w-9 h-9 rounded-full border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 flex items-center justify-center hover:border-[#EF233C] hover:text-[#EF233C] transition-colors shadow-2xs"
              >
                <ChevronLeft size={16} />
              </button>
              <button
                onClick={handleNextFeatured}
                aria-label="Next featured products"
                className="w-9 h-9 rounded-full border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300 flex items-center justify-center hover:border-[#EF233C] hover:text-[#EF233C] transition-colors shadow-2xs"
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </div>

          {loading && featuredSlice.length === 0 ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 sm:gap-6">
              {[...Array(4)].map((_, i) => (
                <div
                  key={i}
                  className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-100 dark:border-slate-800 p-4 flex flex-col justify-between animate-pulse h-80"
                >
                  <div className="w-14 h-4 bg-slate-200 dark:bg-slate-700 rounded-full" />
                  <div className="w-full h-40 bg-slate-100 dark:bg-slate-800 rounded-xl my-3" />
                  <div className="w-3/4 h-4 bg-slate-200 dark:bg-slate-700 rounded" />
                  <div className="w-full h-9 bg-slate-200 dark:bg-slate-700 rounded-xl mt-3" />
                </div>
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5 sm:gap-6">
              {featuredSlice.map((prod) => {
                const wishlisted = isWishlisted(prod.id)
                return (
                  <div
                    key={prod.id}
                    className="bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 overflow-hidden flex flex-col justify-between shadow-2xs hover:shadow-xl hover:border-red-200 dark:hover:border-red-900/50 transition-all duration-300 group"
                  >
                    <div className="relative aspect-square bg-slate-50 dark:bg-slate-800/50 p-4 flex items-center justify-center overflow-hidden">
                      <Link
                        to={`/product/${prod.slug}`}
                        onClick={() => recommendationsApi.trackInteraction(prod.rawId || prod.id, 'CLICK')}
                        className="w-full h-full flex items-center justify-center"
                      >
                        <img
                          src={prod.image || '/assets/exact/prod_iphone_full.png'}
                          alt={prod.name}
                          className="w-full h-full object-contain group-hover:scale-105 transition-transform duration-300"
                        />
                      </Link>

                      {prod.badge && (
                        <span className="absolute top-3 left-3 bg-[#EF233C] text-white text-[10px] font-extrabold px-2.5 py-0.5 rounded-full shadow-xs">
                          {prod.badge}
                        </span>
                      )}

                      <button
                        onClick={() => toggleWishlist(prod)}
                        aria-label={wishlisted ? 'Remove from wishlist' : 'Add to wishlist'}
                        className={`absolute top-3 right-3 w-8 h-8 rounded-full flex items-center justify-center shadow-xs transition-colors ${
                          wishlisted
                            ? 'bg-[#EF233C] text-white'
                            : 'bg-white/90 dark:bg-slate-900/90 text-slate-500 hover:text-[#EF233C]'
                        }`}
                      >
                        <Heart size={15} fill={wishlisted ? 'currentColor' : 'none'} />
                      </button>
                    </div>

                    <div className="p-4 flex-1 flex flex-col justify-between space-y-3">
                      <div>
                        <div className="flex items-center justify-between text-[11px] mb-1">
                          <span className="font-extrabold uppercase tracking-wider text-slate-400 truncate">
                            {prod.brand || prod.category}
                          </span>
                          <span className="inline-flex items-center gap-1 font-bold text-slate-600 dark:text-slate-300">
                            <Star size={12} className="text-amber-400" fill="currentColor" />
                            {Number(prod.rating || 4.5).toFixed(1)}
                          </span>
                        </div>
                        <Link
                          to={`/product/${prod.slug}`}
                          onClick={() => recommendationsApi.trackInteraction(prod.rawId || prod.id, 'CLICK')}
                          className="block text-sm font-bold text-slate-900 dark:text-white hover:text-[#EF233C] line-clamp-2 leading-snug transition-colors"
                        >
                          {prod.name}
                        </Link>
                      </div>

                      <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between gap-2">
                        <div>
                          <div className="text-base font-black text-slate-900 dark:text-white">
                            {formatCurrency(prod.price)}
                          </div>
                          {prod.originalPrice && (
                            <div className="text-[11px] text-slate-400 line-through">
                              {formatCurrency(prod.originalPrice)}
                            </div>
                          )}
                        </div>

                        <button
                          onClick={() => addToCart(prod, 1)}
                          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#EF233C] hover:bg-[#D90429] text-white font-bold text-xs transition-all shadow-xs hover:shadow-md active:scale-95"
                        >
                          <ShoppingCart size={14} />
                          <span>Add</span>
                        </button>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {/* ========================================================
            3.2 DUAL PROMOTIONAL SPLIT BANNERS
        ======================================================== */}
        <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <Link
              to="/shop?category=laptops"
              className="group relative overflow-hidden rounded-3xl bg-[#070B14] text-white p-6 sm:p-8 flex items-center justify-between gap-4 shadow-lg hover:shadow-xl border border-slate-800/80 transition-all"
            >
              <div className="space-y-2.5 max-w-xs relative z-10">
                <span className="inline-block px-2.5 py-0.5 rounded-full bg-white/10 text-[10px] font-extrabold uppercase tracking-wider text-red-300">
                  Workstation Grade
                </span>
                <h3 className="text-xl sm:text-2xl font-black leading-tight">
                  MacBooks &amp; Pro Laptops
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Featherweight design with all-day battery life and blazing silicon performance.
                </p>
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#EF233C] group-hover:translate-x-1 transition-transform pt-1">
                  Shop Laptops <ArrowRight size={13} />
                </span>
              </div>
              <div className="relative w-36 sm:w-48 h-32 sm:h-40 rounded-2xl overflow-hidden shrink-0 bg-black flex items-center justify-center">
                <img
                  src="/assets/custom/promo_laptop.jpg"
                  alt="MacBooks & Pro Laptops"
                  className="w-full h-full object-cover object-center group-hover:scale-105 transition-transform duration-300 mix-blend-lighten"
                />
                <div className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#070B14] via-transparent to-transparent opacity-60" />
              </div>
            </Link>

            <Link
              to="/shop?category=headphones"
              className="group relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#2A0810] via-[#1A080C] to-[#0B0D13] text-white p-6 sm:p-8 flex items-center justify-between gap-4 shadow-lg hover:shadow-xl border border-red-950/60 transition-all"
            >
              <div className="space-y-2.5 max-w-xs relative z-10">
                <span className="inline-block px-2.5 py-0.5 rounded-full bg-[#EF233C]/20 text-[10px] font-extrabold uppercase tracking-wider text-red-300">
                  Hi-Res Acoustics
                </span>
                <h3 className="text-xl sm:text-2xl font-black leading-tight">
                  Wireless ANC Headphones
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Immerse yourself in pure studio sound with adaptive noise cancellation.
                </p>
                <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#EF233C] group-hover:translate-x-1 transition-transform pt-1">
                  Shop Headphones <ArrowRight size={13} />
                </span>
              </div>
              <div className="relative w-36 sm:w-44 h-32 sm:h-40 rounded-2xl overflow-hidden shrink-0 ring-1 ring-white/15 shadow-xl bg-slate-900">
                <img
                  src="/assets/custom/promo_headphones.jpg"
                  alt="Wireless ANC Headphones"
                  className="w-full h-full object-cover object-center group-hover:scale-105 transition-transform duration-300"
                />
              </div>
            </Link>
          </div>
        </section>

        {/* ========================================================
            3.5 AI RECOMMENDATIONS (DEDUPLICATED ACROSS ENTIRE PAGE)
        ======================================================== */}
        {(recsLoading || visibleForYou.length > 0) && (
          <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 border-t border-slate-200/80 dark:border-slate-800/80">
            <RecommendationSection
              title="Recommended For You"
              subtitle="Personalized picks tailored to your browsing, cart, and preferences"
              badgeLabel="Smart Recommendations"
              items={visibleForYou}
              loading={recsLoading}
            />
          </section>
        )}

        {visibleInterests.length > 0 && (
          <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 border-t border-slate-200/80 dark:border-slate-800/80">
            <RecommendationSection
              title="Based on Your Interests"
              subtitle="Curated from the categories and products you explore most"
              badgeLabel="Preferred Categories"
              items={visibleInterests}
              preferredCategories={preferredCats}
            />
          </section>
        )}

        {visibleRecent.length > 0 && (
          <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 border-t border-slate-200/80 dark:border-slate-800/80">
            <RecommendationSection
              title="Your Recently Viewed"
              subtitle="Pick up right where you left off"
              badgeLabel="Browsing History"
              items={visibleRecent}
            />
          </section>
        )}
      </div>

      {/* ========================================================
          4. TRENDING ELECTRONICS FULL-WIDTH BANNER
      ======================================================== */}
      <section className="w-full bg-[#0B0D13] text-white pt-10 pb-10 px-4 sm:px-6 lg:px-8 border-t border-red-950/60 relative overflow-hidden mt-14 sm:mt-20">
        <div className="absolute top-0 right-0 w-1/3 h-full bg-gradient-to-l from-[#EF233C]/20 to-transparent pointer-events-none" />
        <div className="absolute -left-20 -bottom-20 w-80 h-80 bg-red-600/15 rounded-full blur-3xl pointer-events-none" />

        <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-8 items-center relative z-10">
          <div className="lg:col-span-5 space-y-4 text-center lg:text-left">
            <span className="inline-block text-[11px] font-extrabold uppercase tracking-wider text-[#EF233C]">
              Cloud Cart Curated
            </span>
            <h2 className="text-2xl sm:text-3xl md:text-4xl font-black tracking-tight leading-tight">
              Trending <span className="text-[#EF233C]">Electronics</span>
            </h2>
            <p className="text-slate-300 text-xs sm:text-sm leading-relaxed max-w-md mx-auto lg:mx-0">
              Stay ahead with verified flagship releases, smart wearables, and next-gen accessories.
            </p>
            <div className="pt-1">
              <Link
                to={PATHS.SHOP}
                className="inline-flex items-center gap-2 px-7 py-3 rounded-full bg-[#EF233C] hover:bg-[#D90429] text-white font-bold text-xs tracking-wide transition-all shadow-lg shadow-red-600/30 hover:scale-105 active:scale-95"
              >
                <span>Shop Trending</span>
                <ArrowRight size={14} />
              </Link>
            </div>
          </div>

          <div className="lg:col-span-7 flex items-center justify-center lg:justify-end">
            <img
              src="/assets/exact/trending_devices.png"
              alt="Trending Electronics"
              className="w-full max-w-md h-auto object-contain select-none filter drop-shadow-[0_15px_30px_rgba(239,35,60,0.3)]"
            />
          </div>
        </div>
      </section>
    </div>
  )
}

export default HomePage
