import React, { useState, useEffect, useRef } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  X,
  Upload,
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Eye,
  Download,
  Trash2,
  ShieldCheck,
  SlidersHorizontal,
  Columns2,
  Lock,
  Loader2,
  Palette,
  Camera,
  User as UserIcon,
  Ruler,
  Shirt,
  Leaf,
  Watch,
  Footprints,
  ShoppingBag,
  Layers,
  Star,
  Gem,
  Tag,
} from 'lucide-react'
import {
  Product,
  TryOnEligibility,
  PhotoValidationReport,
  TryOnSessionResponse,
  RecommendedProductItem,
} from '../../types'
import { tryOnApi } from '../../api/baseApi'
import { useAuth } from '../../hooks/useAuth'
import { useToast } from '../../hooks/useToast'
import { extractApiErrorMessage } from '../../functionality/errorUtils'
import { formatCurrency } from '../../functionality/formatters'
import { Button } from '../ui/Button'
import { RecommendationSection } from '../recommendations/RecommendationSection'
import { PATHS } from '../../routes/routes'

interface VirtualTryOnModalProps {
  isOpen: boolean
  onClose: () => void
  product: Product
  eligibility: TryOnEligibility
}

export const VirtualTryOnModal: React.FC<VirtualTryOnModalProps> = ({
  isOpen,
  onClose,
  product,
  eligibility,
}) => {
  const { isAuthenticated } = useAuth()
  const { showToast } = useToast()
  const location = useLocation()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [validating, setValidating] = useState(false)
  const [validationReport, setValidationReport] = useState<PhotoValidationReport | null>(null)
  const [consent, setConsent] = useState(false)

  const [generating, setGenerating] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)
  const [result, setResult] = useState<TryOnSessionResponse | null>(null)

  const [personBlobUrl, setPersonBlobUrl] = useState<string | null>(null)
  const [generatedBlobUrl, setGeneratedBlobUrl] = useState<string | null>(null)
  const [viewMode, setViewMode] = useState<'slider' | 'side-by-side'>('slider')
  const [dragActive, setDragActive] = useState(false)
  const [sliderPos, setSliderPos] = useState(50)
  const [fullscreenOpen, setFullscreenOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [activeLookTab, setActiveLookTab] = useState<
    'pants' | 'shoes' | 'watches' | 'jewellery' | 'bags' | 'accessories'
  >('pants')

  const sliderContainerRef = useRef<HTMLDivElement>(null)

  // Clean up object URLs on unmount or reset
  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
      if (personBlobUrl) URL.revokeObjectURL(personBlobUrl)
      if (generatedBlobUrl) URL.revokeObjectURL(generatedBlobUrl)
    }
  }, [previewUrl, personBlobUrl, generatedBlobUrl])

  // Reset modal session cleanly when product changes
  useEffect(() => {
    setResult(null)
    setSelectedFile(null)
    setPreviewUrl(null)
    setPersonBlobUrl(null)
    setGeneratedBlobUrl(null)
    setValidationReport(null)
    setErrorMsg(null)
    setConsent(false)
  }, [product.id])

  // Select the first Complete Your Look tab that has catalog products when a try-on result arrives
  useEffect(() => {
    if (!result?.complete_the_look) return
    const order: Array<'pants' | 'shoes' | 'watches' | 'jewellery' | 'bags' | 'accessories'> = [
      'pants',
      'shoes',
      'watches',
      'jewellery',
      'bags',
      'accessories',
    ]
    const firstNonEmpty = order.find((k) => (result.complete_the_look?.[k]?.length || 0) > 0)
    if (firstNonEmpty) setActiveLookTab(firstNonEmpty)
  }, [result])

  if (!isOpen) return null

  const updateSliderFromClientX = (clientX: number) => {
    const el = sliderContainerRef.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    if (rect.width <= 0) return
    const pct = ((clientX - rect.left) / rect.width) * 100
    setSliderPos(Math.min(100, Math.max(0, Math.round(pct))))
  }

  const pid = product.rawId || product.id

  const handleFileChange = async (file: File | null) => {
    setErrorMsg(null)
    setValidationReport(null)
    if (previewUrl) URL.revokeObjectURL(previewUrl)

    if (!file) {
      setSelectedFile(null)
      setPreviewUrl(null)
      return
    }

    const allowedTypes = ['image/jpeg', 'image/png', 'image/webp']
    if (!allowedTypes.includes(file.type)) {
      setErrorMsg('Please select a JPEG, PNG, or WEBP image file.')
      return
    }

    if (file.size > 8 * 1024 * 1024) {
      setErrorMsg('File size must be 8 MB or smaller.')
      return
    }

    const localUrl = URL.createObjectURL(file)
    setSelectedFile(file)
    setPreviewUrl(localUrl)

    if (!isAuthenticated) return

    // Pre-validate with OpenCV, Pillow, and MediaPipe PoseLandmarker
    setValidating(true)
    try {
      const report = await tryOnApi.validatePhoto(pid, file)
      setValidationReport(report)
      if (!report.valid) {
        setErrorMsg(report.errors.join(' '))
      }
    } catch (err: any) {
      setErrorMsg(extractApiErrorMessage(err, 'Could not validate photograph.'))
    } finally {
      setValidating(false)
    }
  }

  const handleGenerate = async () => {
    if (!selectedFile) {
      setErrorMsg('Please upload a clear photo first.')
      return
    }
    if (!consent) {
      setErrorMsg('Please accept the privacy consent checkbox before generating.')
      return
    }
    if (validationReport && !validationReport.valid) {
      setErrorMsg('Please upload a valid photo that passes quality & pose checks.')
      return
    }

    setGenerating(true)
    setErrorMsg(null)

    try {
      const res = await tryOnApi.generateTryOn(pid, selectedFile, consent)
      setResult(res)

      // Fetch private authenticated image blobs
      const [pUrl, gUrl] = await Promise.all([
        tryOnApi.fetchPrivateImageBlobUrl(res.person_image_endpoint),
        res.generated_image_endpoint
          ? tryOnApi.fetchPrivateImageBlobUrl(res.generated_image_endpoint)
          : Promise.resolve(null),
      ])
      setPersonBlobUrl(pUrl)
      setGeneratedBlobUrl(gUrl)
      showToast('Virtual Try-On ready!', 'success')
    } catch (err: any) {
      const msg = extractApiErrorMessage(
        err,
        'Virtual Try-On generation failed. Please try again.'
      )
      setErrorMsg(msg)
      showToast(msg, 'error')
    } finally {
      setGenerating(false)
    }
  }

  const handleDownload = () => {
    if (!generatedBlobUrl || !result) return
    const a = document.createElement('a')
    a.href = generatedBlobUrl
    a.download = `cloudcart-tryon-${result.tryon_uuid.slice(0, 8)}.png`
    document.body.appendChild(a)
    a.click()
    a.remove()
    showToast('Try-On PNG downloaded!', 'success')
  }

  const handleDeleteSession = async () => {
    if (!result) return
    setDeleting(true)
    try {
      await tryOnApi.deleteSession(result.tryon_uuid)
      showToast('Your private photos and try-on result have been permanently deleted.', 'info')
      handleReset()
    } catch (err: any) {
      showToast(extractApiErrorMessage(err, 'Failed to delete session.'), 'error')
    } finally {
      setDeleting(false)
    }
  }

  const handleReset = () => {
    setResult(null)
    setSelectedFile(null)
    if (previewUrl) URL.revokeObjectURL(previewUrl)
    if (personBlobUrl) URL.revokeObjectURL(personBlobUrl)
    if (generatedBlobUrl) URL.revokeObjectURL(generatedBlobUrl)
    setPreviewUrl(null)
    setPersonBlobUrl(null)
    setGeneratedBlobUrl(null)
    setValidationReport(null)
    setErrorMsg(null)
    setConsent(false)
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-3 sm:p-6 overflow-y-auto">
      <div className="relative w-full max-w-5xl bg-white dark:bg-slate-900 rounded-3xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden my-auto max-h-[92vh] flex flex-col">
        {/* Top Modal Header */}
        <div className="px-6 py-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between bg-slate-50/70 dark:bg-slate-950/60 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#EF233C] text-white flex items-center justify-center shrink-0 shadow-sm">
              <Sparkles size={18} />
            </div>
            <div className="min-w-0">
              <h2 className="text-base sm:text-lg font-black text-slate-900 dark:text-white truncate">
                Virtual Try-On
              </h2>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {product.name} • {eligibility.garment_label || 'Fashion'} ({eligibility.garment_type?.replace('_', ' ')})
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <span
              className={`hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10px] font-bold border ${
                eligibility.mock_mode
                  ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border-amber-200 dark:border-amber-800/60'
                  : 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border-emerald-200 dark:border-emerald-800/60'
              }`}
            >
              <span
                className={`w-1.5 h-1.5 rounded-full ${
                  eligibility.mock_mode ? 'bg-amber-500' : 'bg-emerald-500 animate-pulse'
                }`}
              />
              {eligibility.mock_mode ? 'Mock Preview Mode' : 'TryOnCloud Live AI'}
            </span>
            <button
              onClick={onClose}
              aria-label="Close modal"
              className="p-2 rounded-full text-slate-400 hover:text-slate-700 dark:hover:text-white hover:bg-slate-200/60 dark:hover:bg-slate-800 transition-colors"
            >
              <X size={20} />
            </button>
          </div>
        </div>

        {/* Scrollable Content */}
        <div className="p-5 sm:p-7 overflow-y-auto space-y-7 flex-1">
          {!isAuthenticated ? (
            <div className="py-12 text-center max-w-md mx-auto space-y-4">
              <div className="w-16 h-16 rounded-2xl bg-red-50 dark:bg-red-950/50 text-[#EF233C] flex items-center justify-center mx-auto">
                <Lock size={28} />
              </div>
              <h3 className="text-xl font-black text-slate-900 dark:text-white">
                Sign In to Use Virtual Try-On
              </h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                For your privacy and security, personal photographs and AI-generated try-on previews are stored strictly under your private authenticated CloudCart account and automatically deleted after 24 hours.
              </p>
              <div className="pt-2">
                <Link to={PATHS.LOGIN} state={{ from: location }} onClick={onClose}>
                  <Button size="lg">Sign In to Continue</Button>
                </Link>
              </div>
            </div>
          ) : generating ? (
            /* Loading / Generation Animation */
            <div className="py-16 flex flex-col items-center justify-center text-center space-y-5">
              <div className="relative">
                <div className="w-20 h-20 rounded-full border-4 border-red-100 dark:border-red-950 border-t-[#EF233C] animate-spin" />
                <Sparkles
                  size={26}
                  className="text-[#EF233C] absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 animate-pulse"
                />
              </div>
              <div className="space-y-1.5 max-w-md">
                <h3 className="text-lg font-black text-slate-900 dark:text-white">
                  Fitting {eligibility.garment_label || 'Garment'} to Your Photo...
                </h3>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  TryOnCloud AI is synthesizing realistic garment draping, lighting, and folds. This typically takes 10–25 seconds.
                </p>
              </div>
            </div>
          ) : result && personBlobUrl && generatedBlobUrl ? (
            /* Step 3: Result Comparison, Outfit Analysis & Complementary Clothing */
            <div className="space-y-8">
              {result.is_mock && (
                <div className="p-3.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/60 flex items-start gap-2.5 text-xs text-amber-800 dark:text-amber-300">
                  <AlertTriangle size={16} className="shrink-0 mt-0.5" />
                  <div>
                    <strong>Integration Test Mock Preview:</strong> Generated using local mock mode (<code className="font-mono">TRYONCLOUD_MOCK_MODE=true</code>). Configure a live <code className="font-mono">TRYONCLOUD_API_KEY</code> in <code className="font-mono">backend/.env</code> to render genuine photorealistic TryOnCloud AI output.
                  </div>
                </div>
              )}

              {/* Status & Quota Summary */}
              {!result.is_mock && (
                <div className="flex flex-wrap items-center justify-between gap-2 px-3.5 py-2.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200/80 dark:border-emerald-900/50 text-xs text-emerald-800 dark:text-emerald-300">
                  <span className="inline-flex items-center gap-2 font-bold">
                    <Sparkles size={14} />
                    Generated live via TryOnCloud AI
                  </span>
                  <span className="text-[11px] font-semibold opacity-90">
                    {result.rate_limit_remaining} generations remaining this hour • Auto-deletes in 24h
                  </span>
                </div>
              )}

              {/* Comparison Controls */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="inline-flex rounded-xl bg-slate-100 dark:bg-slate-800 p-1">
                  <button
                    type="button"
                    onClick={() => setViewMode('slider')}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                      viewMode === 'slider'
                        ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xs'
                        : 'text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    <SlidersHorizontal size={14} /> Comparison Slider
                  </button>
                  <button
                    type="button"
                    onClick={() => setViewMode('side-by-side')}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                      viewMode === 'side-by-side'
                        ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xs'
                        : 'text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    <Columns2 size={14} /> Side-by-Side
                  </button>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => setFullscreenOpen(true)}
                    leftIcon={<Eye size={14} />}
                  >
                    View
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={handleDownload}
                    leftIcon={<Download size={14} />}
                  >
                    Download PNG
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleReset}
                  >
                    Try Another Photo
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={deleting}
                    onClick={handleDeleteSession}
                    leftIcon={<Trash2 size={14} />}
                    className="text-red-600 hover:bg-red-50 dark:hover:bg-red-950/30"
                  >
                    {deleting ? 'Deleting...' : 'Delete Photos'}
                  </Button>
                </div>
              </div>

              {/* Comparison Canvas */}
              {viewMode === 'slider' ? (
                <div className="space-y-3">
                  <div
                    ref={sliderContainerRef}
                    onPointerDown={(e) => {
                      e.currentTarget.setPointerCapture(e.pointerId)
                      updateSliderFromClientX(e.clientX)
                    }}
                    onPointerMove={(e) => {
                      if (e.buttons > 0) updateSliderFromClientX(e.clientX)
                    }}
                    className="relative max-w-md mx-auto aspect-[3/4] rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-950 select-none shadow-md cursor-ew-resize touch-none"
                  >
                    <img
                      src={generatedBlobUrl}
                      alt="Generated Virtual Try-On"
                      className="w-full h-full object-contain"
                    />
                    <div
                      className="absolute inset-0 overflow-hidden"
                      style={{ clipPath: `inset(0 ${100 - sliderPos}% 0 0)` }}
                    >
                      <img
                        src={personBlobUrl}
                        alt="Original Photo"
                        className="w-full h-full object-contain"
                      />
                    </div>

                    {/* Vertical Divider Line */}
                    <div
                      className="absolute top-0 bottom-0 w-0.5 bg-[#EF233C] pointer-events-none"
                      style={{ left: `${sliderPos}%` }}
                    >
                      <div className="w-7 h-7 rounded-full bg-[#EF233C] text-white text-[10px] font-bold flex items-center justify-center shadow-md -translate-x-1/2 absolute top-1/2 -translate-y-1/2">
                        ⇄
                      </div>
                    </div>

                    <span className="absolute bottom-3 left-3 px-2.5 py-1 rounded-full bg-black/70 text-white text-[10px] font-bold">
                      Original
                    </span>
                    <span className="absolute bottom-3 right-3 px-2.5 py-1 rounded-full bg-[#EF233C] text-white text-[10px] font-bold">
                      AI Try-On
                    </span>
                  </div>

                  <div className="max-w-md mx-auto flex items-center gap-3">
                    <span className="text-[11px] font-bold text-slate-400">Original</span>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={sliderPos}
                      onChange={(e) => setSliderPos(Number(e.target.value))}
                      className="flex-1 accent-[#EF233C]"
                    />
                    <span className="text-[11px] font-bold text-[#EF233C]">Generated</span>
                  </div>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-6 max-w-3xl mx-auto">
                  <div className="space-y-2">
                    <div className="text-xs font-bold text-slate-500 text-center">Original Photo</div>
                    <div className="aspect-[3/4] rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-950">
                      <img src={personBlobUrl} alt="Original" className="w-full h-full object-contain" />
                    </div>
                  </div>
                  <div className="space-y-2">
                    <div className="text-xs font-bold text-[#EF233C] text-center">AI Try-On Preview</div>
                    <div className="aspect-[3/4] rounded-2xl overflow-hidden border-2 border-[#EF233C]/40 bg-slate-50 dark:bg-slate-950 shadow-md">
                      <img src={generatedBlobUrl} alt="Generated" className="w-full h-full object-contain" />
                    </div>
                  </div>
                </div>
              )}

              {/* Personalized AI Appearance, Fit & Green-Shade Styling Analysis */}
              <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-gradient-to-br from-slate-50/90 to-white dark:from-slate-950/70 dark:to-slate-900 p-5 sm:p-6 space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-xl bg-red-50 dark:bg-red-950/40 text-[#EF233C] flex items-center justify-center">
                      <Palette size={17} />
                    </div>
                    <div>
                      <h3 className="text-base font-black text-slate-900 dark:text-white">
                        AI Appearance, Fit &amp; Color Analysis
                      </h3>
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        Tailored evaluation of your skin tone, proportions, garment drape &amp; palette
                      </p>
                    </div>
                  </div>
                  {result.outfit_analysis.model_used && (
                    <span className="text-[10px] font-bold px-2.5 py-1 rounded-full bg-slate-200/80 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                      Vision AI: {result.outfit_analysis.model_used}
                    </span>
                  )}
                </div>

                {result.outfit_analysis.analysis_available ? (
                  <div className="space-y-6">
                    {/* Appearance Profile Grid */}
                    {result.outfit_analysis.appearance_profile && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                        {result.outfit_analysis.appearance_profile.skin_tone && (
                          <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 space-y-1">
                            <div className="flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wider text-slate-500">
                              <UserIcon size={13} className="text-[#EF233C]" />
                              <span>Skin Tone &amp; Undertone</span>
                            </div>
                            <p className="text-sm font-black text-slate-900 dark:text-white">
                              {result.outfit_analysis.appearance_profile.skin_tone}
                              {result.outfit_analysis.appearance_profile.undertone
                                ? ` (${result.outfit_analysis.appearance_profile.undertone} Undertone)`
                                : ''}
                            </p>
                            {result.outfit_analysis.appearance_profile.style_presentation && (
                              <span className="inline-block mt-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-red-50 dark:bg-red-950/50 text-[#EF233C]">
                                {result.outfit_analysis.appearance_profile.style_presentation} Style
                              </span>
                            )}
                          </div>
                        )}
                        {result.outfit_analysis.appearance_profile.body_proportions && (
                          <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 space-y-1">
                            <div className="flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wider text-slate-500">
                              <Ruler size={13} className="text-[#EF233C]" />
                              <span>Body Proportions</span>
                            </div>
                            <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
                              {result.outfit_analysis.appearance_profile.body_proportions}
                            </p>
                          </div>
                        )}
                        {result.outfit_analysis.appearance_profile.clothing_fit && (
                          <div className="p-3.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 space-y-1 sm:col-span-2 lg:col-span-1">
                            <div className="flex items-center gap-1.5 text-[11px] font-extrabold uppercase tracking-wider text-slate-500">
                              <Shirt size={13} className="text-[#EF233C]" />
                              <span>Garment Fit &amp; Drape</span>
                            </div>
                            <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
                              {result.outfit_analysis.appearance_profile.clothing_fit}
                            </p>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Outfit Overview + Visible Palette */}
                    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
                      <div className="lg:col-span-8 space-y-4">
                        <p className="text-xs sm:text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                          {result.outfit_analysis.outfit_description}
                        </p>

                        {result.outfit_analysis.recommended_styles_and_designs &&
                          result.outfit_analysis.recommended_styles_and_designs.length > 0 && (
                            <div className="space-y-2">
                              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-500 flex items-center gap-1.5">
                                <Layers size={13} className="text-[#EF233C]" />
                                Recommended Styles, Cuts &amp; Designs
                              </h4>
                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                                {result.outfit_analysis.recommended_styles_and_designs.map((styleItem, idx) => (
                                  <div
                                    key={idx}
                                    className="p-2.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800 text-xs text-slate-700 dark:text-slate-300 flex items-start gap-2"
                                  >
                                    <span className="text-[#EF233C] font-black">•</span>
                                    <span>{styleItem}</span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}

                        {result.outfit_analysis.styling_suggestions.length > 0 && (
                          <div className="space-y-1.5">
                            <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                              Personal Stylist Recommendations
                            </h4>
                            <ul className="space-y-1.5">
                              {result.outfit_analysis.styling_suggestions.map((tip, i) => (
                                <li
                                  key={i}
                                  className="text-xs text-slate-700 dark:text-slate-300 flex items-start gap-2"
                                >
                                  <CheckCircle2 size={13} className="text-emerald-500 shrink-0 mt-0.5" />
                                  <span>{tip}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>

                      {/* Visible Colors + Extra Skin-Tone Complementary Colors */}
                      <div className="lg:col-span-4 space-y-4">
                        {result.outfit_analysis.visible_colors.length > 0 && (
                          <div className="space-y-2">
                            <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                              Current Outfit Colors
                            </h4>
                            <div className="flex flex-wrap gap-2">
                              {result.outfit_analysis.visible_colors.map((c, idx) => (
                                <div
                                  key={idx}
                                  className="inline-flex items-center gap-2 px-2.5 py-1.5 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800"
                                >
                                  <span
                                    className="w-4 h-4 rounded-full border border-slate-300 shrink-0"
                                    style={{ backgroundColor: c.hex || '#64748b' }}
                                  />
                                  <span className="text-xs font-bold text-slate-800 dark:text-slate-200">
                                    {c.name}
                                  </span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {result.outfit_analysis.recommended_colors &&
                          result.outfit_analysis.recommended_colors.length > 0 && (
                            <div className="space-y-2">
                              <h4 className="text-xs font-extrabold uppercase tracking-wider text-slate-500">
                                Flattering Accent Palette
                              </h4>
                              <div className="space-y-2">
                                {result.outfit_analysis.recommended_colors.map((c, idx) => (
                                  <div
                                    key={idx}
                                    className="flex items-start gap-2.5 p-2 rounded-xl bg-white dark:bg-slate-900 border border-slate-200/80 dark:border-slate-800"
                                  >
                                    <span
                                      className="w-5 h-5 rounded-full border border-slate-300 shrink-0 mt-0.5"
                                      style={{ backgroundColor: c.hex || '#475569' }}
                                    />
                                    <div className="min-w-0">
                                      <p className="text-xs font-bold text-slate-800 dark:text-slate-200">
                                        {c.name}
                                      </p>
                                      {c.why && (
                                        <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-snug">
                                          {c.why}
                                        </p>
                                      )}
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                      </div>
                    </div>

                    {/* Dedicated Shades of Green Guide Tailored to Skin Tone */}
                    {result.outfit_analysis.recommended_green_shades &&
                      result.outfit_analysis.recommended_green_shades.length > 0 && (
                        <div className="rounded-2xl border border-emerald-200/80 dark:border-emerald-900/50 bg-emerald-50/50 dark:bg-emerald-950/20 p-4 space-y-3">
                          <div className="flex items-center gap-2">
                            <Leaf size={15} className="text-emerald-600 dark:text-emerald-400" />
                            <h4 className="text-xs sm:text-sm font-black text-emerald-950 dark:text-emerald-200">
                              Best Shades of Green for Your Skin Tone
                            </h4>
                          </div>
                          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                            {result.outfit_analysis.recommended_green_shades.map((g, idx) => (
                              <div
                                key={idx}
                                className="rounded-xl bg-white dark:bg-slate-900 border border-emerald-100 dark:border-emerald-900/40 p-3 space-y-2 shadow-xs"
                              >
                                <div className="flex items-center gap-2.5">
                                  <span
                                    className="w-7 h-7 rounded-lg border border-black/10 shrink-0 shadow-xs"
                                    style={{ backgroundColor: g.hex || '#1B4D3E' }}
                                  />
                                  <div className="min-w-0">
                                    <p className="text-xs font-black text-slate-900 dark:text-white truncate">
                                      {g.name}
                                    </p>
                                    {g.hex && (
                                      <span className="text-[10px] font-mono text-slate-400 uppercase">
                                        {g.hex}
                                      </span>
                                    )}
                                  </div>
                                </div>
                                {g.why && (
                                  <p className="text-[11px] text-slate-600 dark:text-slate-300 leading-snug">
                                    {g.why}
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500 dark:text-slate-400">
                    {result.outfit_analysis.reason ||
                      'Vision-language outfit analysis is available for live AI-generated try-on results.'}
                  </p>
                )}
              </div>

              {/* Complete Your Stylish Look: Clothing, Footwear, Watches, Jewellery, Bags & Accessories */}
              <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <span className="inline-block text-[10px] font-extrabold uppercase tracking-wider text-[#EF233C]">
                      Curated Full-Outfit Pairing
                    </span>
                    <h3 className="text-base sm:text-lg font-black text-slate-900 dark:text-white">
                      Complete Your Look — Clothing, Footwear, Watches, Jewellery, Bags &amp; Accessories
                    </h3>
                  </div>
                  <div className="inline-flex flex-wrap gap-1.5 bg-slate-100 dark:bg-slate-800/80 p-1 rounded-xl">
                    {(
                      [
                        { key: 'pants', label: 'Pants', icon: Shirt },
                        { key: 'shoes', label: 'Shoes', icon: Footprints },
                        { key: 'watches', label: 'Watches', icon: Watch },
                        { key: 'jewellery', label: 'Jewellery', icon: Gem },
                        { key: 'bags', label: 'Bags', icon: ShoppingBag },
                        { key: 'accessories', label: 'Accessories', icon: Tag },
                      ] as const
                    ).map(({ key, label, icon: TabIcon }) => {
                      const count = result.complete_the_look?.[key]?.length || 0
                      const active = activeLookTab === key
                      return (
                        <button
                          key={key}
                          type="button"
                          onClick={() => setActiveLookTab(key)}
                          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                            active
                              ? 'bg-white dark:bg-slate-900 text-slate-900 dark:text-white shadow-xs'
                              : 'text-slate-500 hover:text-slate-800 dark:hover:text-slate-200'
                          }`}
                        >
                          <TabIcon size={13} className={active ? 'text-[#EF233C]' : ''} />
                          <span>{label}</span>
                          {count > 0 && (
                            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-red-50 dark:bg-red-950/50 text-[#EF233C]">
                              {count}
                            </span>
                          )}
                        </button>
                      )
                    })}
                  </div>
                </div>

                {/* Stylist Advice Banner for Active Category */}
                {result.outfit_analysis.complete_look_guidance?.[activeLookTab] && (
                  <div className="px-4 py-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/80 dark:border-slate-800 text-xs text-slate-700 dark:text-slate-300 flex items-start gap-2.5">
                    <Sparkles size={14} className="text-[#EF233C] shrink-0 mt-0.5" />
                    <span>
                      <strong className="text-slate-900 dark:text-white capitalize">
                        AI {activeLookTab} Styling Tip:
                      </strong>{' '}
                      {result.outfit_analysis.complete_look_guidance[activeLookTab]}
                    </span>
                  </div>
                )}

                {/* Real Database Products for Selected Outfit Slot */}
                {(() => {
                  const slotItems: RecommendedProductItem[] =
                    result.complete_the_look?.[activeLookTab] || []
                  if (slotItems.length === 0) {
                    return (
                      <div className="p-5 rounded-2xl border border-dashed border-slate-200 dark:border-slate-800 text-center text-xs text-slate-500 dark:text-slate-400">
                        No active in-stock {activeLookTab} products are currently listed in CloudCart catalog. Check the other outfit tabs above or follow the stylist pairing guide.
                      </div>
                    )
                  }
                  return (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                      {slotItems.map((item) => (
                        <Link
                          key={item.id}
                          to={`/product/${item.slug}`}
                          onClick={onClose}
                          className="group rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden hover:border-[#EF233C]/40 hover:shadow-md transition-all flex flex-col"
                        >
                          <div className="aspect-square bg-slate-50 dark:bg-slate-950 p-3 flex items-center justify-center overflow-hidden">
                            <img
                              src={item.image_url || ''}
                              alt={item.name}
                              className="w-full h-full object-contain group-hover:scale-105 transition-transform duration-300"
                            />
                          </div>
                          <div className="p-3.5 space-y-1.5 flex-1 flex flex-col justify-between">
                            <div>
                              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                {item.category_name || activeLookTab}
                              </span>
                              <h4 className="text-xs font-bold text-slate-900 dark:text-white line-clamp-2 group-hover:text-[#EF233C] transition-colors">
                                {item.name}
                              </h4>
                              <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1 line-clamp-2">
                                {item.reason}
                              </p>
                            </div>
                            <div className="flex items-center justify-between pt-2 border-t border-slate-100 dark:border-slate-800">
                              <span className="text-sm font-black text-slate-900 dark:text-white">
                                {formatCurrency(Number(item.price))}
                              </span>
                              <span className="inline-flex items-center gap-0.5 text-[11px] font-bold text-amber-500">
                                <Star size={11} className="fill-amber-400 text-amber-400" />
                                {Number(item.rating || 4.5).toFixed(1)}
                              </span>
                            </div>
                          </div>
                        </Link>
                      ))}
                    </div>
                  )
                })()}
              </div>

              {/* Discover Clothing That Complements Your Outfit */}
              {result.complementary_products && result.complementary_products.length > 0 && (
                <div className="pt-2 border-t border-slate-200 dark:border-slate-800">
                  <RecommendationSection
                    title="Discover Clothing That Complements Your Outfit"
                    subtitle="Actual in-stock apparel from CloudCart matched to your tried-on look"
                    badgeLabel="Complete the Look"
                    items={result.complementary_products}
                  />
                </div>
              )}
            </div>
          ) : (
            /* Step 1: Upload Photo + Guidelines + Pre-Validation */
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-7 items-start">
              {/* Left: Photo Requirements & Garment Summary */}
              <div className="lg:col-span-5 space-y-5">
                <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/80 dark:border-slate-800 flex items-center gap-4">
                  <img
                    src={product.image}
                    alt={product.name}
                    className="w-16 h-20 object-contain rounded-xl bg-white p-1 border border-slate-200 shrink-0"
                  />
                  <div className="min-w-0">
                    <span className="inline-block text-[10px] font-extrabold uppercase tracking-wider text-[#EF233C]">
                      {eligibility.garment_label || 'Fashion Piece'}
                    </span>
                    <h3 className="text-sm font-bold text-slate-900 dark:text-white line-clamp-2">
                      {product.name}
                    </h3>
                    <span className="inline-block mt-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-200">
                      {eligibility.garment_type === 'lower_body' ||
                      eligibility.garment_type === 'full_body' ||
                      eligibility.garment_type === 'footwear'
                        ? 'Full-Body Photo Required'
                        : 'Half-Body or Full-Body Accepted'}
                    </span>
                  </div>
                </div>

                <div className="p-4 rounded-2xl border border-slate-200 dark:border-slate-800 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-extrabold uppercase tracking-wider text-slate-700 dark:text-slate-200">
                    <Camera size={15} className="text-[#EF233C]" />
                    <span>Photo Guidelines for Best Fit</span>
                  </div>
                  <ul className="space-y-2">
                    {eligibility.photo_requirements.map((req, idx) => (
                      <li key={idx} className="text-xs text-slate-600 dark:text-slate-300 flex items-start gap-2">
                        <CheckCircle2 size={14} className="text-emerald-500 shrink-0 mt-0.5" />
                        <span>{req}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="p-3.5 rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200/80 dark:border-emerald-900/50 flex items-start gap-2.5 text-[11px] text-emerald-800 dark:text-emerald-300">
                  <ShieldCheck size={16} className="shrink-0 mt-0.5" />
                  <span>
                    <strong>Privacy Protected:</strong> Photos are stored privately, validated via OpenCV &amp; MediaPipe, never shared publicly, and auto-deleted within 24 hours.
                  </span>
                </div>
              </div>

              {/* Right: Upload Dropzone, Live Validation & Consent */}
              <div className="lg:col-span-7 space-y-4">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  className="hidden"
                  onChange={(e) => handleFileChange(e.target.files?.[0] || null)}
                />

                {!previewUrl ? (
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    onDragOver={(e) => {
                      e.preventDefault()
                      setDragActive(true)
                    }}
                    onDragLeave={() => setDragActive(false)}
                    onDrop={(e) => {
                      e.preventDefault()
                      setDragActive(false)
                      const droppedFile = e.dataTransfer.files?.[0] || null
                      handleFileChange(droppedFile)
                    }}
                    className={`w-full h-56 sm:h-64 rounded-2xl border-2 border-dashed flex flex-col items-center justify-center gap-3 p-6 text-center transition-all group ${
                      dragActive
                        ? 'border-[#EF233C] bg-red-50/60 dark:bg-red-950/30 ring-4 ring-[#EF233C]/10'
                        : 'border-slate-300 dark:border-slate-700 hover:border-[#EF233C] bg-slate-50/70 dark:bg-slate-800/30'
                    }`}
                  >
                    <div className="w-12 h-12 rounded-2xl bg-red-50 dark:bg-red-950/50 text-[#EF233C] flex items-center justify-center group-hover:scale-110 transition-transform">
                      <Upload size={22} />
                    </div>
                    <div>
                      <p className="text-sm font-bold text-slate-900 dark:text-white">
                        {dragActive ? 'Drop Photo Here' : 'Click or Drag & Drop Your Photograph'}
                      </p>
                      <p className="text-xs text-slate-500 mt-1">
                        JPEG, PNG or WEBP • Max 8 MB • Min 360x480px
                      </p>
                    </div>
                  </button>
                ) : (
                  <div className="space-y-3">
                    <div className="relative h-64 rounded-2xl overflow-hidden border border-slate-200 dark:border-slate-800 bg-slate-100 dark:bg-slate-950 flex items-center justify-center">
                      <img src={previewUrl} alt="Upload Preview" className="h-full object-contain" />
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="absolute bottom-3 right-3 px-3 py-1.5 rounded-lg bg-black/75 text-white text-xs font-bold hover:bg-black transition-colors"
                      >
                        Change Photo
                      </button>
                    </div>

                    {/* CV Validation Status Bar */}
                    {validating ? (
                      <div className="p-3 rounded-xl bg-slate-100 dark:bg-slate-800 flex items-center gap-2 text-xs font-semibold text-slate-600 dark:text-slate-300">
                        <Loader2 size={14} className="animate-spin text-[#EF233C]" />
                        <span>Validating resolution, lighting, blur, and MediaPipe body pose...</span>
                      </div>
                    ) : validationReport ? (
                      <div
                        className={`p-3.5 rounded-xl border text-xs space-y-2 ${
                          validationReport.valid
                            ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-900 text-emerald-800 dark:text-emerald-300'
                            : 'bg-red-50 dark:bg-red-950/30 border-red-200 dark:border-red-900 text-red-700 dark:text-red-300'
                        }`}
                      >
                        <div className="flex items-center justify-between font-bold">
                          <span className="flex items-center gap-1.5">
                            {validationReport.valid ? (
                              <CheckCircle2 size={15} />
                            ) : (
                              <AlertTriangle size={15} />
                            )}
                            {validationReport.valid
                              ? 'Photo Passed AI Quality & Pose Checks'
                              : 'Photo Did Not Meet Try-On Requirements'}
                          </span>
                          <span className="text-[11px] opacity-80">
                            {validationReport.width}x{validationReport.height}px • {validationReport.framing_detected.replace('_', ' ')}
                          </span>
                        </div>
                        {validationReport.warnings.map((w, i) => (
                          <p key={i} className="text-[11px] text-amber-700 dark:text-amber-300">
                            Note: {w}
                          </p>
                        ))}
                      </div>
                    ) : null}
                  </div>
                )}

                {errorMsg && (
                  <div className="p-3.5 rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 text-xs text-red-700 dark:text-red-300 flex items-start gap-2">
                    <AlertTriangle size={15} className="shrink-0 mt-0.5" />
                    <span>{errorMsg}</span>
                  </div>
                )}

                {/* Customer Privacy & Consent */}
                <label className="flex items-start gap-2.5 p-3 rounded-xl border border-slate-200 dark:border-slate-800 cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40 transition-colors">
                  <input
                    type="checkbox"
                    checked={consent}
                    onChange={(e) => setConsent(e.target.checked)}
                    className="mt-0.5 w-4 h-4 accent-[#EF233C]"
                  />
                  <span className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                    I consent to uploading my photo for private AI Virtual Try-On rendering via TryOnCloud. I understand images are never shared publicly and automatically expire after 24 hours.
                  </span>
                </label>

                <Button
                  size="lg"
                  className="w-full"
                  disabled={
                    !selectedFile ||
                    !consent ||
                    validating ||
                    generating ||
                    (validationReport !== null && !validationReport.valid)
                  }
                  onClick={handleGenerate}
                  leftIcon={<Sparkles size={17} />}
                >
                  Generate Virtual Try-On
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Fullscreen View Modal */}
      {fullscreenOpen && generatedBlobUrl && (
        <div
          className="fixed inset-0 z-[60] bg-black/90 flex items-center justify-center p-4"
          onClick={() => setFullscreenOpen(false)}
        >
          <button
            type="button"
            onClick={() => setFullscreenOpen(false)}
            className="absolute top-5 right-5 p-2.5 rounded-full bg-white/10 text-white hover:bg-white/20"
          >
            <X size={22} />
          </button>
          <img
            src={generatedBlobUrl}
            alt="Fullscreen Virtual Try-On"
            className="max-h-[90vh] max-w-[90vw] object-contain rounded-xl shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          />
        </div>
      )}
    </div>
  )
}
