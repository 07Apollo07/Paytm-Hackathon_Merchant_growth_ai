import "server-only"

/**
 * One function per screen. Endpoint paths are the API contract (see frontend/README.md).
 * The fixture builders run only when the API is unset or unreachable.
 */
import type {
  BillReviewView,
  ConsoleView,
  DeviceView,
  HomeView,
  KhataView,
  MoneyView,
  OffersView,
  ReorderView,
  SoundboxView,
  StockView,
  WhatsAppView,
} from "@/types/api"
import * as mock from "@/lib/mock-api/views"
import { apiGet } from "./client"

/** The demo merchant. Real auth replaces this when the API adds sessions. */
export const MERCHANT_ID = process.env.SAAKH_DEMO_MERCHANT_ID ?? mock.MERCHANTS.SUNITA_MERCHANT_ID
export const WHATSAPP_MERCHANT_ID = process.env.SAAKH_WHATSAPP_MERCHANT_ID ?? mock.MERCHANTS.RAJU_MERCHANT_ID

const m = (path: string, merchantId = MERCHANT_ID) => `/merchants/${encodeURIComponent(merchantId)}${path}`

export const getHome = () => apiGet<HomeView>(m("/home"), mock.homeView)
export const getStock = () => apiGet<StockView>(m("/stock"), mock.stockView)
export const getBill = (billId: string) =>
  apiGet<BillReviewView>(`/bills/${encodeURIComponent(billId)}`, () => mock.billView(billId))
export const getKhata = () => apiGet<KhataView>(m("/khata"), mock.khataView)
export const getReorder = () => apiGet<ReorderView>(m("/reorder-draft"), mock.reorderView)
export const getMoney = () => apiGet<MoneyView>(m("/money"), mock.moneyView)
export const getOffers = () => apiGet<OffersView>(m("/offers"), mock.offersView)
export const getDevice = () => apiGet<DeviceView>(m("/device"), mock.deviceView)
export const getSoundbox = () => apiGet<SoundboxView>(m("/soundbox"), mock.soundboxView)
export const getWhatsApp = () => apiGet<WhatsAppView>(m("/whatsapp", WHATSAPP_MERCHANT_ID), mock.whatsappView)
export const getConsole = (days = 30) => apiGet<ConsoleView>(`/console?days=${days}`, mock.consoleView)
