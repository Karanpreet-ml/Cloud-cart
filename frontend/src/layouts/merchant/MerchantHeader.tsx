import React from 'react'
import { Menu, LogOut, Store, ExternalLink, CheckCircle } from 'lucide-react'
import ThemeToggle from '../../components/common/ThemeToggle'
import LangSwitcher from '../../components/common/LangSwitcher'
import NotificationDropdown from '../../components/common/NotificationDropdown'
import { useAuth } from '../../hooks/useAuth'

interface MerchantHeaderProps {
  onToggleMobile: () => void
  storeName?: string
}

export const MerchantHeader: React.FC<MerchantHeaderProps> = ({
  onToggleMobile,
  storeName = 'plumb tools',
}) => {
  const { user, logout } = useAuth()
  const displayStore = user?.storeName || storeName

  return (
    <header className="h-16 px-3 sm:px-6 bg-white dark:bg-slate-900 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2 sticky top-0 z-30">
      <div className="flex items-center gap-2 sm:gap-4 min-w-0">
        <button
          type="button"
          onClick={onToggleMobile}
          className="lg:hidden p-2 rounded-lg text-slate-500 hover:text-slate-900 hover:bg-slate-100 dark:text-slate-400 dark:hover:text-white dark:hover:bg-slate-800 shrink-0"
          aria-label="Toggle Navigation"
        >
          <Menu size={20} />
        </button>

        <div className="flex items-center gap-2.5 sm:gap-3 min-w-0">
          <div className="lg:hidden w-8 h-8 sm:w-9 sm:h-9 rounded-xl bg-[#EF233C] text-white flex items-center justify-center shadow-xs shrink-0">
            <Store size={17} />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <h1 className="text-sm font-black text-slate-900 dark:text-white leading-tight truncate max-w-[125px] sm:max-w-[240px]">
                {displayStore}
              </h1>
            </div>
            <div className="flex items-center gap-1 text-[10px] sm:text-[11px] text-emerald-600 dark:text-emerald-400 font-bold whitespace-nowrap">
              <CheckCircle size={11} className="shrink-0" />
              <span>Seller Verified</span>
            </div>
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5 sm:gap-3 shrink-0">
        <div className="hidden sm:block">
          <LangSwitcher />
        </div>
        <ThemeToggle />
        <NotificationDropdown />

        <div className="h-5 w-px bg-slate-200 dark:bg-slate-800 mx-0.5 hidden sm:block" />

        <a
          href="/"
          target="_blank"
          rel="noopener noreferrer"
          className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 transition-colors"
        >
          <ExternalLink size={13} />
          <span>Customer Storefront</span>
        </a>

        <button
          type="button"
          onClick={() => logout('merchant')}
          className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-lg border border-red-200 dark:border-red-900/60 text-xs font-semibold text-[#EF233C] hover:bg-red-50 dark:hover:bg-red-950/30 transition-colors shrink-0"
          title="Sign out of Merchant Console"
        >
          <LogOut size={14} />
          <span className="hidden sm:inline">Sign Out</span>
        </button>
      </div>
    </header>
  )
}

export default MerchantHeader
