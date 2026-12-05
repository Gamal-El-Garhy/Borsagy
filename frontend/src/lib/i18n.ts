import type { Language } from "./types";

export interface Copy {
  appTitle: string;
  appSubtitle: string;
  freeData: string;
  refresh: string;
  refreshing: string;
  latestCandle: string;
  investorMode: string;
  analystMode: string;
  advisorView: string;
  portfolioView: string;
  marketView: string;
  loading: string;
  requestError: string;
  noData: string;
  ticker: string;
  company: string;
  currentPrice: string;
  change: string;
  egp: string;
  buy: string;
  sell: string;
  hold: string;
  entryPrice: string;
  quantity: string;
  getAdvice: string;
  advisorTitle: string;
  advisorDescription: string;
  netPnl: string;
  trailingStop: string;
  nextTarget: string;
  support: string;
  resistance: string;
  guidance: string;
  showDetails: string;
  hideDetails: string;
  savePortfolio: string;
  saving: string;
  saved: string;
  riskBanner: string;
  portfolioTitle: string;
  portfolioDescription: string;
  balance: string;
  marketValue: string;
  costBasis: string;
  totalNetPnl: string;
  openPositions: string;
  noHoldings: string;
  close: string;
  addPosition: string;
  add: string;
  importing: string;
  importFile: string;
  exportExcel: string;
  exportCsv: string;
  sampleExcel: string;
  printReport: string;
  concentrationAlerts: string;
  stockConcentration: string;
  sectorConcentration: string;
  geopoliticalAlert: string;
  marketTitle: string;
  marketDescription: string;
  index: string;
  starter8: string;
  egx30: string;
  egx33: string;
  egx100: string;
  shariahOnly: string;
  refreshMarket: string;
  noMarketData: string;
  analystTitle: string;
  analystDescription: string;
  dateRange: string;
  startDate: string;
  endDate: string;
  runBacktest: string;
  winRate: string;
  netReturn: string;
  maxDrawdown: string;
  sharpeRatio: string;
  profitFactor: string;
  trades: string;
  noTrades: string;
  downloadTrades: string;
  backtestError: string;
  chartUnavailable: string;
  supportLine: string;
  resistanceLine: string;
  targetExit: string;
  stopExit: string;
  endExit: string;
  exitReasonLabel: string;
  csvEntryDate: string;
  csvExitDate: string;
  csvEntryPrice: string;
  csvExitPrice: string;
  csvNetPnl: string;
  csvNetReturn: string;
  ofValue: string;
  sectorUnknown: string;
  adviceHold: string;
  adviceProfit: string;
  adviceSupport: string;
  emptyDateError: string;
}

export const COPY: Record<Language, Copy> = {
  en: {
    appTitle: "Borsagy",
    appSubtitle: "Your EGX market, made clearer.",
    freeData: "Free Data (EOD / ~15-min delay)",
    refresh: "Refresh",
    refreshing: "Refreshing…",
    latestCandle: "Latest candle",
    investorMode: "Investor",
    analystMode: "Pro Analyst",
    advisorView: "My Stock Advisor",
    portfolioView: "My Portfolio",
    marketView: "Market Pulse",
    loading: "Loading market data…",
    requestError: "Unable to load data. Please try again.",
    noData: "No data available for this selection.",
    ticker: "Ticker",
    company: "Company",
    currentPrice: "Current price",
    change: "Daily change",
    egp: "EGP",
    buy: "Buy",
    sell: "Sell",
    hold: "Hold",
    entryPrice: "Your buy price",
    quantity: "Quantity",
    getAdvice: "Get advice",
    advisorTitle: "Your stock advisor",
    advisorDescription: "A clear view of your position, backed by market data.",
    netPnl: "Net P&L",
    trailingStop: "Trailing stop",
    nextTarget: "Next target",
    support: "Support",
    resistance: "Resistance",
    guidance: "What this means",
    showDetails: "Show details & chart",
    hideDetails: "Hide details & chart",
    savePortfolio: "Save to my portfolio",
    saving: "Saving…",
    saved: "Position saved to your portfolio.",
    riskBanner: "High geopolitical risk — review your position carefully.",
    portfolioTitle: "Your portfolio",
    portfolioDescription: "Your open positions and their live value.",
    balance: "Portfolio balance",
    marketValue: "Market value",
    costBasis: "Cost basis",
    totalNetPnl: "Total net P&L",
    openPositions: "Open positions",
    noHoldings: "No open positions yet. Add one to start tracking it.",
    close: "Sell / Close",
    addPosition: "Add a position",
    add: "Add position",
    importing: "Importing…",
    importFile: "Import holdings",
    exportExcel: "Export Excel",
    exportCsv: "Export CSV",
    sampleExcel: "Download sample Excel",
    printReport: "Print report",
    concentrationAlerts: "Portfolio alerts",
    stockConcentration: "Stock concentration above 30%",
    sectorConcentration: "Sector concentration above 30%",
    geopoliticalAlert: "High geopolitical risk",
    marketTitle: "Market pulse",
    marketDescription: "A simple snapshot of the EGX watchlist.",
    index: "Index",
    starter8: "Starter 8",
    egx30: "EGX 30",
    egx33: "EGX 33",
    egx100: "EGX 100",
    shariahOnly: "Shariah only (EGX 33)",
    refreshMarket: "Refresh market",
    noMarketData: "No stocks match these filters.",
    analystTitle: "Pro analyst",
    analystDescription: "Read price action and test a strategy on your chosen dates.",
    dateRange: "Date range",
    startDate: "Start date",
    endDate: "End date",
    runBacktest: "Run backtest",
    winRate: "Win rate",
    netReturn: "Net return",
    maxDrawdown: "Max drawdown",
    sharpeRatio: "Sharpe ratio",
    profitFactor: "Profit factor",
    trades: "Trade history",
    noTrades: "No trades in this date range.",
    downloadTrades: "Download trades CSV",
    backtestError: "Unable to run the backtest for these dates.",
    chartUnavailable: "Chart data is temporarily unavailable.",
    supportLine: "Support",
    resistanceLine: "Resistance",
    targetExit: "Target",
    stopExit: "Stop loss",
    endExit: "End of data",
    exitReasonLabel: "Exit reason",
    csvEntryDate: "Entry date",
    csvExitDate: "Exit date",
    csvEntryPrice: "Entry price",
    csvExitPrice: "Exit price",
    csvNetPnl: "Net P&L (EGP)",
    csvNetReturn: "Net return %",
    ofValue: "of portfolio value",
    sectorUnknown: "Other sector",
    adviceHold: "Consider holding and protect your position with a trailing stop.",
    adviceProfit: "Price is near resistance. Consider reviewing your profit target.",
    adviceSupport: "Price has moved below a recent support level. Review your risk.",
    emptyDateError: "Choose a valid start and end date.",
  },
  ar: {
    appTitle: "بورصجي",
    appSubtitle: "سوقك المصري بصورة أوضح.",
    freeData: "بيانات مجانية (إغلاق يومي / تأخير ~15 دقيقة)",
    refresh: "تحديث",
    refreshing: "جارٍ التحديث…",
    latestCandle: "آخر شمعة",
    investorMode: "وضع المستثمر",
    analystMode: "وضع المحلل",
    advisorView: "مستشارك",
    portfolioView: "محفظتي",
    marketView: "السوق",
    loading: "جارٍ تحميل بيانات السوق…",
    requestError: "تعذر تحميل البيانات. حاول مرة أخرى.",
    noData: "لا توجد بيانات لهذا الاختيار.",
    ticker: "الرمز",
    company: "الشركة",
    currentPrice: "السعر الحالي",
    change: "التغير اليومي",
    egp: "جنيه",
    buy: "شراء",
    sell: "بيع",
    hold: "احتفاظ",
    entryPrice: "سعر الشراء",
    quantity: "الكمية",
    getAdvice: "احصل على النصيحة",
    advisorTitle: "مستشارك للأسهم",
    advisorDescription: "رؤية واضحة لمركزك مدعومة ببيانات السوق.",
    netPnl: "صافي الربح والخسارة",
    trailingStop: "وقف الخسارة المتحرك",
    nextTarget: "الهدف التالي",
    support: "الدعم",
    resistance: "المقاومة",
    guidance: "ماذا تعني النتيجة؟",
    showDetails: "تفاصيل أكتر والشارت",
    hideDetails: "إخفاء التفاصيل والشارت",
    savePortfolio: "حفظ في محفظتي",
    saving: "جارٍ الحفظ…",
    saved: "تم حفظ المركز في محفظتك.",
    riskBanner: "مخاطر جيوسياسية مرتفعة — راجع مركزك بعناية.",
    portfolioTitle: "محفظتك",
    portfolioDescription: "مراكزك المفتوحة وقيمتها الحالية.",
    balance: "رصيد المحفظة",
    marketValue: "القيمة السوقية",
    costBasis: "تكلفة الشراء",
    totalNetPnl: "إجمالي صافي الربح والخسارة",
    openPositions: "المراكز المفتوحة",
    noHoldings: "لا توجد مراكز مفتوحة بعد. أضف مركزًا لمتابعته.",
    close: "بيع / إغلاق",
    addPosition: "إضافة مركز",
    add: "إضافة المركز",
    importing: "جارٍ الاستيراد…",
    importFile: "استيراد المراكز",
    exportExcel: "تصدير Excel",
    exportCsv: "تصدير CSV",
    sampleExcel: "تحميل نموذج Excel تجريبي",
    printReport: "طباعة التقرير",
    concentrationAlerts: "تنبيهات المحفظة",
    stockConcentration: "تركيز السهم يتجاوز ٣٠٪",
    sectorConcentration: "تركيز القطاع يتجاوز ٣٠٪",
    geopoliticalAlert: "مخاطر جيوسياسية مرتفعة",
    marketTitle: "نبض السوق",
    marketDescription: "ملخص بسيط للأسهم المصرية.",
    index: "المؤشر",
    starter8: "أهم ٨ أسهم",
    egx30: "إي جي إكس ٣٠",
    egx33: "إي جي إكس ٣٣",
    egx100: "إي جي إكس ١٠٠",
    shariahOnly: "أسهم الشريعة فقط (EGX 33)",
    refreshMarket: "تحديث السوق",
    noMarketData: "لا توجد أسهم مطابقة لهذه الاختيارات.",
    analystTitle: "وضع المحلل",
    analystDescription: "حلل حركة السعر واختبر الاستراتيجية خلال الفترة المحددة.",
    dateRange: "الفترة الزمنية",
    startDate: "من تاريخ",
    endDate: "إلى تاريخ",
    runBacktest: "تشغيل الاختبار",
    winRate: "نسبة الصفقات الرابحة",
    netReturn: "صافي العائد",
    maxDrawdown: "أقصى تراجع",
    sharpeRatio: "نسبة شارب",
    profitFactor: "معامل الربح",
    trades: "سجل الصفقات",
    noTrades: "لا توجد صفقات خلال هذه الفترة.",
    downloadTrades: "تحميل سجل الصفقات CSV",
    backtestError: "تعذر تشغيل الاختبار خلال هذه الفترة.",
    chartUnavailable: "بيانات الرسم غير متاحة مؤقتًا.",
    supportLine: "دعم",
    resistanceLine: "مقاومة",
    targetExit: "هدف",
    stopExit: "وقف خسارة",
    endExit: "نهاية البيانات",
    exitReasonLabel: "سبب الإغلاق",
    csvEntryDate: "تاريخ الدخول",
    csvExitDate: "تاريخ الخروج",
    csvEntryPrice: "سعر الدخول",
    csvExitPrice: "سعر الخروج",
    csvNetPnl: "صافي الربح بالجنيه",
    csvNetReturn: "صافي العائد ٪",
    ofValue: "من قيمة المحفظة",
    sectorUnknown: "قطاعات أخرى",
    adviceHold: "يمكنك الاحتفاظ مع حماية مركزك بوقف خسارة متحرك.",
    adviceProfit: "السعر قريب من المقاومة. راجع هدف جني الأرباح.",
    adviceSupport: "السعر هبط دون مستوى دعم قريب. راجع مستوى المخاطرة.",
    emptyDateError: "اختر تاريخ بداية ونهاية صحيحين.",
  },
};

const arabicSectors: Record<string, string> = {
  Banking: "المصارف",
  Chemicals: "الكيماويات",
  Construction: "الإنشاءات",
  "Financial Services": "الخدمات المالية",
  "Healthcare and Pharmaceuticals": "الرعاية الصحية والأدوية",
  Industrial: "الصناعة",
  "Real Estate": "العقارات",
  Telecommunications: "الاتصالات",
  Transportation: "النقل",
  Unknown: "غير معروف",
};

export function sectorName(sector: string, language: Language): string {
  if (language === "en") return sector;
  return arabicSectors[sector] ?? COPY.ar.sectorUnknown;
}

export function signalName(direction: string, language: Language): string {
  const copy = COPY[language];
  if (direction === "BUY") return copy.buy;
  if (direction === "SELL") return copy.sell;
  return copy.hold;
}

export function adviceName(action: string, language: Language): string {
  if (language === "en") {
    if (action === "TAKE_PROFIT_ZONE") return "Take-profit zone";
    if (action === "CAUTION_SUPPORT_BREAK") return "Support break caution";
    return "Hold with trailing stop";
  }
  if (action === "TAKE_PROFIT_ZONE") return "منطقة جني الأرباح";
  if (action === "CAUTION_SUPPORT_BREAK") return "تنبيه: كسر مستوى الدعم";
  return "احتفاظ مع وقف خسارة متحرك";
}

export function guidanceText(action: string, language: Language): string {
  const copy = COPY[language];
  if (action === "TAKE_PROFIT_ZONE") return copy.adviceProfit;
  if (action === "CAUTION_SUPPORT_BREAK") return copy.adviceSupport;
  return copy.adviceHold;
}

export function warningText(warning: string, language: Language): string {
  if (language === "en") return warning;
  const geopolitical = warning.match(/^RED: GEOPOLITICAL HIGH RISK for (.+)$/);
  if (geopolitical) return `${COPY.ar.geopoliticalAlert}: ${geopolitical[1]}`;
  const stock = warning.match(/^Stock concentration above [^:]+: (.+)$/);
  if (stock) return `${COPY.ar.stockConcentration}: ${stock[1]}`;
  const sector = warning.match(/^Sector concentration above [^:]+: (.+)$/);
  if (sector) {
    return `${COPY.ar.sectorConcentration}: ${sectorName(sector[1], language)}`;
  }
  return COPY.ar.requestError;
}

export function exitReason(reason: string, language: Language): string {
  const copy = COPY[language];
  if (reason === "TARGET") return copy.targetExit;
  if (reason === "STOP_LOSS") return copy.stopExit;
  return copy.endExit;
}
