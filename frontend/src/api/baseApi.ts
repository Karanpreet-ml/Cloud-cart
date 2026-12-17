import apiClient from './client'
import {
  User,
  Product,
  Category,
  CartItem,
  Order,
  LoginCredentials,
  RegisterCredentials,
  AuthResponse,
  Review,
  ImportedProduct,
  ImportedProductListResponse,
  ImportStats,
  CategorizationResult,
  ConfirmAddProductPayload,
  ScrapeUrlPayload,
  ScrapeUrlResponse,
  SaveScrapedItemsPayload,
  RecommendedProductItem,
  BasedOnInterestsResponse,
  BrowsingHistoryItem,
  TryOnEligibility,
  PhotoValidationReport,
  TryOnSessionResponse,
} from '../types'

export const authApi = {
  login: async (credentials: LoginCredentials): Promise<AuthResponse> => {
    const res = await apiClient.post('/auth/login', credentials)
    return res.data
  },
  register: async (data: RegisterCredentials): Promise<AuthResponse> => {
    const rawRole = (data.role || 'customer').toLowerCase()
    const role = rawRole === 'merchant' || rawRole === 'seller' ? 'MERCHANT' : 'CUSTOMER'
    const payload = {
      ...data,
      name: data.name,
      full_name: data.name,
      role,
      store_name: data.storeName || (data as any).store_name,
      storeName: data.storeName || (data as any).store_name,
      confirm_password: data.confirmPassword || (data as any).confirm_password,
    }
    const res = await apiClient.post('/auth/register', payload)
    return res.data
  },
  getMe: async (): Promise<User> => {
    const res = await apiClient.get('/auth/me')
    return res.data
  },
  logout: async (): Promise<void> => {
    try {
      await apiClient.post('/auth/logout')
    } catch (e) {
      // Ignore errors on logout
    }
  },
}

export const productsApi = {
  getProducts: async (params?: Record<string, any>): Promise<any> => {
    const res = await apiClient.get('/products/', { params })
    return res.data
  },
  getProductById: async (id: string | number): Promise<Product> => {
    const res = await apiClient.get(`/products/${id}`)
    return res.data
  },
  getProductBySlug: async (slug: string): Promise<Product> => {
    const res = await apiClient.get(`/products/slug/${slug}`)
    return res.data
  },
  createProduct: async (productData: Partial<Product>): Promise<Product> => {
    const res = await apiClient.post('/products/', productData)
    return res.data
  },
  updateProduct: async (id: string | number, productData: Partial<Product>): Promise<Product> => {
    const res = await apiClient.put(`/products/${id}`, productData)
    return res.data
  },
  deleteProduct: async (id: string | number): Promise<void> => {
    await apiClient.delete(`/products/${id}`)
  },
  updateStock: async (id: string | number, stock_delta?: number, stock?: number): Promise<Product> => {
    const payload: Record<string, any> = {}
    if (stock_delta !== undefined) payload.stock_delta = stock_delta
    if (stock !== undefined) payload.stock = stock
    const res = await apiClient.patch(`/products/${id}/stock`, payload)
    return res.data
  },
  uploadProductImage: async (file: File, productId?: string | number): Promise<{ image_url: string; filename: string }> => {
    const formData = new FormData()
    formData.append('file', file)
    const url = productId ? `/products/${productId}/image` : '/products/upload-image'
    const res = await apiClient.post(url, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return res.data
  },
  uploadMultipleProductImages: async (files: File[]): Promise<{ image_urls: string[]; filenames: string[]; count: number }> => {
    const formData = new FormData()
    files.forEach((f) => formData.append('files', f))
    const res = await apiClient.post('/products/upload-multiple-images', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return res.data
  },
  suggestCategory: async (payload: {
    name: string
    description?: string
    brand?: string
    image_url?: string
  }): Promise<{
    category_id: number
    category_name: string
    category_slug: string
    subcategory?: string | null
    confidence: number
    reason: string
  }> => {
    const res = await apiClient.post('/products/suggest-category', payload, { timeout: 30000 })
    return res.data
  },
}

export const categoriesApi = {
  getCategories: async (): Promise<Category[]> => {
    const res = await apiClient.get('/categories/')
    return res.data
  },
  createCategory: async (categoryData: Partial<Category>): Promise<Category> => {
    const res = await apiClient.post('/categories/', categoryData)
    return res.data
  },
  updateCategory: async (id: string | number, categoryData: Partial<Category>): Promise<Category> => {
    const res = await apiClient.put(`/categories/${id}`, categoryData)
    return res.data
  },
  deleteCategory: async (id: string | number): Promise<void> => {
    await apiClient.delete(`/categories/${id}`)
  },
  uploadCategoryImage: async (file: File): Promise<{ image_url: string; filename: string; message: string }> => {
    const formData = new FormData()
    formData.append('file', file)
    const res = await apiClient.post('/categories/upload-image', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    return res.data
  },
}

export const cartApi = {
  getCart: async (): Promise<any> => {
    const res = await apiClient.get('/cart/')
    return res.data
  },
  addItem: async (productId: number, quantity: number = 1): Promise<any> => {
    const res = await apiClient.post('/cart/items', { product_id: productId, quantity })
    return res.data
  },
  updateItem: async (itemId: number, quantity: number): Promise<any> => {
    const res = await apiClient.put(`/cart/items/${itemId}`, { quantity })
    return res.data
  },
  removeItem: async (itemId: number): Promise<any> => {
    const res = await apiClient.delete(`/cart/items/${itemId}`)
    return res.data
  },
  clearCart: async (): Promise<any> => {
    const res = await apiClient.delete('/cart/clear')
    return res.data
  },
}

export const ordersApi = {
  createOrder: async (orderData: any): Promise<any> => {
    const payload = {
      ...orderData,
      shipping_address: orderData.shipping_address || orderData.shippingAddress || 'Standard Delivery Address',
      shippingAddress: orderData.shipping_address || orderData.shippingAddress || 'Standard Delivery Address',
      payment_method: orderData.payment_method || orderData.paymentMethod || 'Credit Card',
      paymentMethod: orderData.payment_method || orderData.paymentMethod || 'Credit Card',
    }
    const res = await apiClient.post('/orders/', payload)
    return res.data
  },
  getOrders: async (): Promise<any[]> => {
    const res = await apiClient.get('/orders/')
    return res.data
  },
  getOrderById: async (id: string | number): Promise<any> => {
    const res = await apiClient.get(`/orders/${id}`)
    return res.data
  },
  getAllOrdersAdmin: async (): Promise<any[]> => {
    const res = await apiClient.get('/orders/admin/all')
    return res.data
  },
  updateOrderStatus: async (id: string | number, status: string): Promise<any> => {
    const res = await apiClient.put(`/orders/${id}/status`, { status })
    return res.data
  },
  updateOrderTracking: async (id: string | number, tracking_number: string): Promise<any> => {
    const res = await apiClient.patch(`/orders/${id}/tracking`, { tracking_number })
    return res.data
  },
  getMerchantOrders: async (): Promise<any[]> => {
    const res = await apiClient.get('/orders/merchant/my-orders')
    return res.data
  },
}

export const paymentsApi = {
  processPayment: async (data: { order_id: number; payment_method: string }): Promise<any> => {
    const res = await apiClient.post('/payments/process', data)
    return res.data
  },
  getOrderPayments: async (orderId: number): Promise<any[]> => {
    const res = await apiClient.get(`/payments/order/${orderId}`)
    return res.data
  },
  getAllPaymentsAdmin: async (): Promise<any[]> => {
    const res = await apiClient.get('/payments/admin/all')
    return res.data
  },
}

export const usersApi = {
  getProfile: async (): Promise<User> => {
    const res = await apiClient.get('/users/profile')
    return res.data
  },
  updateProfile: async (data: Partial<User>): Promise<User> => {
    const res = await apiClient.put('/users/profile', data)
    return res.data
  },
  getAllUsers: async (): Promise<User[]> => {
    const res = await apiClient.get('/users/')
    return res.data
  },
  updateUser: async (id: string | number, data: Partial<User>): Promise<User> => {
    const res = await apiClient.put(`/users/${id}`, data)
    return res.data
  },
  deleteUser: async (id: string | number): Promise<void> => {
    await apiClient.delete(`/users/${id}`)
  },
  getUserActivity: async (id: string | number): Promise<any> => {
    const res = await apiClient.get(`/users/${id}/activity`)
    return res.data
  },
}

export const wishlistApi = {
  getWishlist: async (): Promise<any[]> => {
    const res = await apiClient.get('/wishlist/')
    return res.data
  },
  addToWishlist: async (productId: number): Promise<any> => {
    const res = await apiClient.post('/wishlist/', { product_id: productId })
    return res.data
  },
  removeFromWishlist: async (productId: number): Promise<any> => {
    const res = await apiClient.delete(`/wishlist/${productId}`)
    return res.data
  },
}

export const reviewsApi = {
  getProductReviews: async (productId: number): Promise<Review[]> => {
    const res = await apiClient.get(`/reviews/product/${productId}`)
    return res.data
  },
  createReview: async (reviewData: { product_id: number; rating: number; title?: string; comment: string }): Promise<Review> => {
    const res = await apiClient.post('/reviews/', reviewData)
    return res.data
  },
  deleteReview: async (reviewId: number): Promise<void> => {
    await apiClient.delete(`/reviews/${reviewId}`)
  },
}

export const importsApi = {
  getAdminImportedProducts: async (params?: Record<string, any>): Promise<ImportedProductListResponse> => {
    const res = await apiClient.get('/imports/admin/products', { params })
    return res.data
  },
  getImportStats: async (): Promise<ImportStats> => {
    const res = await apiClient.get('/imports/admin/stats')
    return res.data
  },
  updateImportStatus: async (productId: number | string, status: string): Promise<ImportedProduct> => {
    const res = await apiClient.patch(`/imports/admin/products/${productId}/status`, { status })
    return res.data
  },
  deleteImportedProduct: async (productId: number | string): Promise<{ message: string; id: number }> => {
    const res = await apiClient.delete(`/imports/admin/products/${productId}`)
    return res.data
  },
  getMerchantImportedProducts: async (params?: Record<string, any>): Promise<ImportedProductListResponse> => {
    const res = await apiClient.get('/imports/merchant/products', { params })
    return res.data
  },
  addImportedProductToStore: async (productId: number | string): Promise<ImportedProduct> => {
    const res = await apiClient.post(`/imports/merchant/add-product/${productId}`)
    return res.data
  },
  categorizeImportedProduct: async (productId: number | string, forceRecategorize: boolean = false): Promise<CategorizationResult> => {
    const res = await apiClient.post(`/imports/categorize/${productId}`, null, {
      params: { force_recategorize: forceRecategorize },
      timeout: 45000,
    })
    return res.data
  },
  confirmAndAddProduct: async (productId: number | string, data: ConfirmAddProductPayload): Promise<ImportedProduct> => {
    const res = await apiClient.post(`/imports/confirm-add/${productId}`, data)
    return res.data
  },
  scrapeProducts: async (data: ScrapeUrlPayload): Promise<ScrapeUrlResponse> => {
    const res = await apiClient.post('/imports/scrape', data, { timeout: 120000 })
    return res.data
  },
  approveAndCategorizeAdmin: async (productId: number | string): Promise<ImportedProduct> => {
    const res = await apiClient.post(`/imports/admin/products/${productId}/approve`, null, { timeout: 45000 })
    return res.data
  },
  autoAddMerchantProduct: async (productId: number | string): Promise<ImportedProduct> => {
    const res = await apiClient.post(`/imports/merchant/auto-add/${productId}`, null, { timeout: 45000 })
    return res.data
  },
  saveScrapedItems: async (data: SaveScrapedItemsPayload): Promise<ScrapeUrlResponse> => {
    const res = await apiClient.post('/imports/save-scraped-items', data, { timeout: 120000 })
    return res.data
  },
  clearUnapprovedImports: async (): Promise<{ message: string; deleted_count: number }> => {
    const res = await apiClient.post('/imports/admin/clear-unapproved')
    return res.data
  },
  recategorizeClothingAdmin: async (useLiveAi: boolean = false): Promise<{
    updated_count: number
    breakdown: Record<string, number>
    message: string
  }> => {
    const res = await apiClient.post('/imports/admin/recategorize-clothing', null, {
      params: { use_live_ai: useLiveAi },
      timeout: 120000,
    })
    return res.data
  },
}

export const recommendationsApi = {
  trackInteraction: async (
    productId: number | string,
    interactionType: 'VIEW' | 'CLICK' | 'CART_ADD' | 'PURCHASE'
  ): Promise<void> => {
    try {
      const numericId = typeof productId === 'number' ? productId : parseInt(String(productId), 10)
      if (!numericId || Number.isNaN(numericId)) return
      await apiClient.post('/recommendations/track', {
        product_id: numericId,
        interaction_type: interactionType,
      })
    } catch {
      // Never block UI flow on analytics tracking errors
    }
  },
  getSimilar: async (productId: number | string, limit: number = 8): Promise<RecommendedProductItem[]> => {
    const res = await apiClient.get(`/recommendations/similar/${productId}`, { params: { limit } })
    return res.data
  },
  getFrequentlyBoughtTogether: async (
    productId: number | string,
    limit: number = 6
  ): Promise<RecommendedProductItem[]> => {
    const res = await apiClient.get(`/recommendations/frequently-bought-together/${productId}`, {
      params: { limit },
    })
    return res.data
  },
  getForYou: async (limit: number = 8): Promise<RecommendedProductItem[]> => {
    const res = await apiClient.get('/recommendations/for-you', { params: { limit } })
    return res.data
  },
  getBasedOnInterests: async (limit: number = 8): Promise<BasedOnInterestsResponse> => {
    const res = await apiClient.get('/recommendations/based-on-interests', { params: { limit } })
    return res.data
  },
  getBrowsingHistory: async (limit: number = 8): Promise<BrowsingHistoryItem[]> => {
    const res = await apiClient.get('/recommendations/browsing-history', { params: { limit } })
    return res.data
  },
  getPurchaseBased: async (limit: number = 8): Promise<RecommendedProductItem[]> => {
    const res = await apiClient.get('/recommendations/purchase-based', { params: { limit } })
    return res.data
  },
}

export const tryOnApi = {
  checkEligibility: async (productId: number | string): Promise<TryOnEligibility> => {
    const res = await apiClient.get(`/tryon/eligibility/${productId}`)
    return res.data
  },
  validatePhoto: async (
    productId: number | string,
    file: File
  ): Promise<PhotoValidationReport> => {
    const formData = new FormData()
    formData.append('product_id', String(productId))
    formData.append('person_image', file)
    const res = await apiClient.post('/tryon/validate-photo', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 30000,
    })
    return res.data
  },
  generateTryOn: async (
    productId: number | string,
    file: File,
    consent: boolean
  ): Promise<TryOnSessionResponse> => {
    const formData = new FormData()
    formData.append('product_id', String(productId))
    formData.append('consent', String(consent))
    formData.append('person_image', file)
    const res = await apiClient.post('/tryon/generate', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 95000,
    })
    return res.data
  },
  getSessions: async (): Promise<TryOnSessionResponse[]> => {
    const res = await apiClient.get('/tryon/sessions')
    return res.data
  },
  fetchPrivateImageBlobUrl: async (endpointPath: string): Promise<string> => {
    // Strip duplicate /api/v1 prefix because apiClient already uses config.apiBaseUrl (/api/v1)
    const cleanPath = endpointPath.replace(/^\/api\/v1/, '')
    const res = await apiClient.get(cleanPath, { responseType: 'blob' })
    return URL.createObjectURL(res.data)
  },
  deleteSession: async (tryonUuid: string): Promise<void> => {
    await apiClient.delete(`/tryon/sessions/${tryonUuid}`)
  },
}
