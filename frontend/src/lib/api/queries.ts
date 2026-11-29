import "server-only"

/**
 * One function per screen. Paths and shapes are the Saakh API's (API/app/saakh/routes.py, models.py).
 */
import type {
  BillReviewView,
  ConsoleView,
  DeviceView,
  HomeView,
  KhataView,
  MerchantSummary,
  MoneyView,
  OffersView,
  ReorderView,
  SoundboxView,
  StockView,
  WhatsAppView,
} from "@/types/api"
import { apiGet } from "./client"

/** The demo merchants. Accepts a merchant UUID or the API's demo alias. Real auth replaces this later. */
export const MERCHANT_ID = process.env.SAAKH_MERCHANT_ID || "sunita"
export const WHATSAPP_MERCHANT_ID = process.env.SAAKH_WHATSAPP_MERCHANT_ID || "raju"

const m = (path: string, merchantId = MERCHANT_ID) => `/merchants/${encodeURIComponent(merchantId)}${path}`

export const getMerchants = () => apiGet<MerchantSummary[]>("/merchants")
export const getHome = () => apiGet<HomeView>(m("/home"))
export const getStock = () => apiGet<StockView>(m("/stock"))
export const getBill = (billId: string) => apiGet<BillReviewView>(`/purchase-bills/${encodeURIComponent(billId)}`)
export const getKhata = () => apiGet<KhataView>(m("/khata"))
export const getReorder = () => apiGet<ReorderView>(m("/reorder-draft"))
export const getMoney = () => apiGet<MoneyView>(m("/money"))
export const getOffers = () => apiGet<OffersView>(m("/offers"))
export const getDevice = () => apiGet<DeviceView>(m("/device"))
export const getSoundbox = () => apiGet<SoundboxView>(m("/soundbox"))
export const getWhatsApp = () => apiGet<WhatsAppView>(m("/whatsapp", WHATSAPP_MERCHANT_ID))
export const getConsole = (days = 30) => apiGet<ConsoleView>(`/console?days=${days}`)
