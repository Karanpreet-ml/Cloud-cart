export interface Category {
  id: string | number
  name: string
  slug: string
  icon?: string
  description?: string
  image?: string
  image_url?: string
  itemCount?: number
  product_count?: number
  salesCount?: number
  revenue?: number
  status?: 'Active' | 'Paused'
  is_active?: boolean
  discountLabel?: string
  rawId?: number
}

export interface Product {
  id: string | number
  rawId?: number
  name: string
  slug: string
  description: string
  price: number
  originalPrice?: number
  original_price?: number
  category: string
  categoryObj?: { id?: number; name?: string; slug?: string }
  categoryId?: number
  category_id?: number
  subcategory?: string | null
  stock: number
  brand?: string
  badge?: string
  rating: number
  reviewsCount?: number
  reviews_count?: number
  image?: string
  imageUrl?: string
  image_url?: string
  isFeatured?: boolean
  is_featured?: boolean
  isPaused?: boolean
  is_active?: boolean
  merchantId?: string | number
  merchantName?: string
  storeName?: string
  created_at?: string
}

export interface Review {
  id: string | number
  productId: string | number
  userName: string
  rating: number
  date: string
  comment: string
  avatar?: string
}

export interface ImportedProduct {
  id: number | string
  name: string
  slug: string
  description?: string
  price: number
  original_price?: number
  originalPrice?: number
  brand?: string
  badge?: string
  stock: number
  image_url?: string
  image?: string
  category_id: number
  category_name?: string
  category_slug?: string
  subcategory?: string | null
  merchant_id?: number | null
  store_name?: string
  is_active: boolean
  rating: number
  reviews_count: number
  import_uuid?: string
  source_platform?: string
  source_id?: string
  source_url?: string
  source_metadata?: Record<string, any>
  title_fingerprint?: string
  import_status: 'ACTIVE' | 'FLAGGED_DUPLICATE' | 'APPROVED' | 'REJECTED' | 'SELLER_CATALOG' | string
  duplicate_of_id?: number | null
  duplicate_score?: number | null
  duplicate_reason?: string | null
  imported_at?: string
  created_at: string
  category?: { id?: number; name?: string; slug?: string }
  already_added?: boolean
  seller_product_id?: number | string | null
}

export interface ImportedProductListResponse {
  items: ImportedProduct[]
  total: number
  page: number
  size: number
  pages: number
}

export interface ImportStats {
  total_imported: number
  pending_review: number
  approved: number
  rejected: number
  active: number
  platforms: Record<string, number>
}

export interface CategorizationResult {
  product_id: number
  product_name: string
  current_category_id?: number
  current_category_name?: string
  suggested_category_id?: number
  suggested_category_name?: string
  suggested_category_slug?: string
  subcategory?: string
  confidence: number
  status: 'Categorized' | 'Needs Manual Review' | string
  reason: string
  is_cached?: boolean
  available_categories: Array<{ id: number; name: string; slug: string; description?: string }>
}

export interface ConfirmAddProductPayload {
  category_id: number
  subcategory?: string
  stock?: number
  price?: number
}

export interface ScrapedItemPreview {
  source_platform: string
  source_id: string
  source_url: string
  title: string
  name: string
  description?: string
  price: number
  original_price?: number
  brand?: string
  image_url?: string
  rating?: number
  reviews_count?: number
  source_metadata?: Record<string, any>
}

export interface SaveScrapedItemsPayload {
  items: any[]
  source_platform?: string
  category_id?: number
  publish_live?: boolean
}

export interface ScrapeUrlPayload {
  url: string
  max_pages?: number
  category_id?: number
  save_to_db?: boolean
}

export interface ScrapeUrlResponse {
  batch_id: string
  source_platform: string
  target_url: string
  total_extracted: number
  imported_count: number
  flagged_count: number
  skipped_count: number
  failed_count: number
  message: string
  products: ImportedProduct[]
  scraped_items?: ScrapedItemPreview[]
}

export interface RecommendedProductItem {
  id: number
  name: string
  slug: string
  description?: string
  price: number | string
  original_price?: number | string | null
  brand?: string | null
  badge?: string | null
  stock: number
  image_url?: string | null
  category_id: number
  category_name?: string | null
  category_slug?: string | null
  store_name?: string | null
  rating: number | string
  reviews_count: number
  is_featured: boolean
  is_active: boolean
  score: number
  reason: string
  recommendation_type: string
}

export interface PreferredCategoryItem {
  id: number
  name: string
  slug: string
  preference_score: number
}

export interface BasedOnInterestsResponse {
  preferred_categories: PreferredCategoryItem[]
  recommendations: RecommendedProductItem[]
}

export interface BrowsingHistoryItem {
  id: number
  name: string
  slug: string
  price: number | string
  original_price?: number | string | null
  brand?: string | null
  stock: number
  image_url?: string | null
  category_id: number
  category_name?: string | null
  category_slug?: string | null
  rating: number | string
  viewed_at: string
}

export interface TryOnEligibility {
  product_id: number
  eligible: boolean
  garment_type?:
    | 'upper_body'
    | 'lower_body'
    | 'full_body'
    | 'footwear'
    | 'watches'
    | 'jewellery'
    | 'bags'
    | 'accessories'
    | null
  garment_label?: string | null
  photo_requirements: string[]
  reason: string
  mock_mode: boolean
}

export interface PhotoValidationReport {
  valid: boolean
  width: number
  height: number
  format: string
  file_size_bytes: number
  brightness: number
  blur_score: number
  person_detected: boolean
  pose_confidence: number
  framing_detected: string
  errors: string[]
  warnings: string[]
}

export interface OutfitColorItem {
  name: string
  hex?: string | null
  why?: string | null
}

export interface AppearanceProfilePayload {
  skin_tone?: string | null
  undertone?: string | null
  style_presentation?: string | null
  body_proportions?: string | null
  clothing_fit?: string | null
}

export interface CompleteLookGuidance {
  pants?: string | null
  shoes?: string | null
  watches?: string | null
  jewellery?: string | null
  bags?: string | null
  accessories?: string | null
}

export interface CompleteLookBuckets {
  pants: RecommendedProductItem[]
  shoes: RecommendedProductItem[]
  watches: RecommendedProductItem[]
  jewellery: RecommendedProductItem[]
  bags: RecommendedProductItem[]
  accessories: RecommendedProductItem[]
}

export interface OutfitAnalysisPayload {
  analysis_available: boolean
  model_used?: string | null
  reason?: string | null
  outfit_description?: string | null
  appearance_profile?: AppearanceProfilePayload | null
  visible_colors: OutfitColorItem[]
  recommended_green_shades?: OutfitColorItem[]
  recommended_colors?: OutfitColorItem[]
  recommended_styles_and_designs?: string[]
  styling_suggestions: string[]
  complete_look_guidance?: CompleteLookGuidance | null
}

export interface TryOnSessionResponse {
  tryon_uuid: string
  product_id: number
  product_name: string
  garment_type: string
  status: string
  is_mock: boolean
  person_image_endpoint: string
  generated_image_endpoint?: string | null
  validation_report: PhotoValidationReport
  outfit_analysis: OutfitAnalysisPayload
  complementary_products: RecommendedProductItem[]
  complete_the_look?: CompleteLookBuckets
  rate_limit_remaining: number
  expires_at: string
  created_at: string
}
