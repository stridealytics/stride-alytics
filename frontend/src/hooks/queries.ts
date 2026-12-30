/** React Query hooks wrapping the typed API client. */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";

import {
  alertsApi,
  authApi,
  dashboardApi,
  gateApi,
  greeksApi,
  logsApi,
  marketApi,
  paperApi,
  picksApi,
  dailyPicksApi,
  portfolioApi,
  regimeApi,
  screenerApi,
  settingsApi,
  sizingApi,
  symbolsApi,
  tradesApi,
  watchlistApi,
  analysisApi,
  analyticsApi,
  pipelineApi,
} from "../api/endpoints";
import { extractErrorMessage, withApiErrorLogging } from "../api/errors";
import { isUsMarketOpen } from "../utils/marketHours";
import type {
  TickerAnalysis,
  ScenarioParams,
  SavedScenario,
  ScenarioResult,
  AckRequest,
  BandUsage,
  DashboardSummary,
  ExitAlertsData,
  Severity,
  GateCheckRequest,
  GateData,
  GreeksInputs,
  LogFilters,
  PortfolioCreate,
  MasterGate,
  PortfolioSummary,
  RegimeHistoryRow,
  RegimeScoreData,
  ScreenerFilters,
  SettingsUpdate,
  ThresholdInfo,
  SizingRequest,
  SizingResult,
  SymbolFlag,
  TradeClose,
  TradeCreate,
  TradeOut,
  UserSettings,
  Watchlist,
} from "../types";
import type { PickList } from "../types";

/** Log and show a failure for actions whose page has no inline error message. */
const withApiErrorToast = (context: string, fallback: string) => (err: unknown) => {
  withApiErrorLogging(context, fallback)(err);
  toast.error(`${fallback}: ${extractErrorMessage(err)}`);
};

// --- Auth ---

export const useMe = () =>
  useQuery({
    queryKey: ["auth", "me"],
    queryFn: () => authApi.me(),
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

// --- Screener ---

export const useRunScreener = () => {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (filters: ScreenerFilters) => screenerApi.run(filters),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["screener"] }),
    onError: withApiErrorLogging("screener.run", "Screener request failed"),
  });
};

export const useScreenerLimits = () =>
  useQuery({
    queryKey: ["screener", "limits"],
    queryFn: () => screenerApi.limits(),
    refetchOnMount: true, // rarely changes
    staleTime: 60 * 60 * 1000,
  });

// --- Greeks ---

export const useCalculateGreeks = () =>
  useMutation({
    mutationFn: (inputs: GreeksInputs) => greeksApi.calculate(inputs),
    onError: withApiErrorToast("greeks.calculate", "Greeks calculation failed"),
  });

// --- Regime ---

export const useRegime = (symbol: string, lookbackDays = 30) =>
  useQuery({
    queryKey: ["regime", symbol, lookbackDays],
    queryFn: () => regimeApi.get(symbol, lookbackDays),
    enabled: !!symbol,
    staleTime: 5 * 60_000,
    refetchInterval: 5 * 60_000,
    refetchIntervalInBackground: false,
  });

// --- Portfolio ---

export const usePortfolios = () =>
  useQuery({
    queryKey: ["portfolios"],
    queryFn: () => portfolioApi.list(),
  });

export const useCreatePortfolio = () => {
  const qc = useQueryClient();
  return useMutation<PortfolioSummary, Error, PortfolioCreate>({
    mutationFn: (body) => portfolioApi.create(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["portfolios"] }),
    onError: withApiErrorToast("portfolio.create", "Could not create portfolio"),
  });
};

export const usePortfolioSummary = (id?: string) =>
  useQuery({
    queryKey: ["portfolio", id, "summary"],
    queryFn: () => portfolioApi.summary(id!),
    enabled: !!id,
  });

// --- Trades ---

export const useTrades = (portfolioId?: string) =>
  useQuery<TradeOut[]>({
    queryKey: ["trades", portfolioId],
    queryFn: () => tradesApi.list(portfolioId!),
    enabled: !!portfolioId,
  });

const TRADE_VIEWS = ["trades", "portfolio", "gate", "logs", "dashboard", "alerts", "risk"];

export const useAllTrades = (enabled: boolean) =>
  useQuery({
    queryKey: ["trades", "all"],
    queryFn: () => tradesApi.listAll({ sort: "entry_date", limit: 200 }),
    enabled,
  });

export const useAddTrade = () => {
  const qc = useQueryClient();
  return useMutation<TradeOut, Error, TradeCreate>({
    mutationFn: (body) => tradesApi.create(body),
    onSuccess: () => {
      for (const key of TRADE_VIEWS) qc.invalidateQueries({ queryKey: [key] });
    },
    onError: (err: unknown) => {
      withApiErrorLogging("trades.create", "Could not add trade")(err);
    },
  });
};

export const useCloseTrade = () => {
  const qc = useQueryClient();
  return useMutation<TradeOut, Error, { tradeId: string; body: TradeClose }>({
    mutationFn: ({ tradeId, body }) => tradesApi.close(tradeId, body),
    onSuccess: () => {
      for (const key of TRADE_VIEWS) qc.invalidateQueries({ queryKey: [key] });
    },
    onError: withApiErrorToast("trades.close", "Could not close trade"),
  });
};

// --- Watchlists ---

export const useWatchlists = () =>
  useQuery<Watchlist[]>({ queryKey: ["watchlists"], queryFn: () => watchlistApi.list() });

export const useCreateWatchlist = () => {
  const qc = useQueryClient();
  return useMutation<Watchlist, Error, { name: string; symbols?: string[] }>({
    mutationFn: ({ name, symbols }) => watchlistApi.create(name, symbols),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlists"] }),
    onError: withApiErrorToast("watchlist.create", "Could not create watchlist"),
  });
};

export const useDeleteWatchlist = () => {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: (id) => watchlistApi.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlists"] }),
    onError: withApiErrorToast("watchlist.delete", "Could not delete watchlist"),
  });
};

export const useAddSymbol = () => {
  const qc = useQueryClient();
  return useMutation<Watchlist, Error, { id: string; symbol: string }>({
    mutationFn: ({ id, symbol }) => watchlistApi.addSymbol(id, symbol),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlists"] }),
    onError: withApiErrorToast("watchlist.add_symbol", "Could not add symbol"),
  });
};

export const useRemoveSymbol = () => {
  const qc = useQueryClient();
  return useMutation<Watchlist, Error, { id: string; symbol: string }>({
    mutationFn: ({ id, symbol }) => watchlistApi.removeSymbol(id, symbol),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlists"] }),
    onError: withApiErrorToast("watchlist.remove_symbol", "Could not remove symbol"),
  });
};

/** Quotes for a watchlist's symbols (refetched every 60 s while the page is open). */
export const useQuotes = (symbols: readonly string[]) =>
  useQuery({
    queryKey: ["quotes", [...symbols].sort().join(",")],
    queryFn: () => marketApi.tickers(symbols),
    enabled: symbols.length > 0,
    staleTime: 30_000,
    refetchInterval: 60_000,
  });

export interface LiveQuote {
  price: number;
  change_percent: number;
}

/**
 * Latest price for one ticker: fetched on load, then every 30 s while the market is open.
 * Placeholder ("fallback") or missing data is an error, never a made-up price; after a failed
 * refresh `data` still holds the last good quote and `isError` is true.
 */
export const useLiveQuote = (symbol: string) =>
  useQuery<LiveQuote>({
    queryKey: ["live-quote", symbol],
    queryFn: async () => {
      const payload = await marketApi.tickers([symbol]);
      const raw = payload.source === "fallback" ? undefined : payload.data?.[symbol];
      const price = raw ? parseFloat(raw.price) : NaN;
      const change = raw ? parseFloat(raw.change_percent) : NaN;
      // Throwing keeps the last good price (marked stale) instead of replacing it with nothing.
      if (!Number.isFinite(price) || !Number.isFinite(change)) {
        throw new Error(`No live quote for ${symbol}`);
      }
      return { price, change_percent: change };
    },
    enabled: !!symbol,
    staleTime: 15_000,
    refetchInterval: () => (isUsMarketOpen() ? 30_000 : false),
    refetchIntervalInBackground: false,
    retry: false,
  });

// --- Settings ---

export const useSettings = () =>
  useQuery<UserSettings>({ queryKey: ["settings"], queryFn: () => settingsApi.get() });

export const useUpdateSettings = () => {
  const qc = useQueryClient();
  return useMutation<UserSettings, Error, SettingsUpdate>({
    mutationFn: (body) => settingsApi.update(body),
    onSuccess: (data) => {
      qc.setQueryData(["settings"], data);
      qc.invalidateQueries({ queryKey: ["settings", "thresholds"] });
      qc.invalidateQueries({ queryKey: ["logs"] });
    },
    onError: withApiErrorToast("settings.update", "Could not save settings"),
  });
};

export const useThresholdInfo = () =>
  useQuery<ThresholdInfo>({
    queryKey: ["settings", "thresholds"],
    queryFn: () => settingsApi.thresholdInfo(),
  });

// --- Logs ---

export const useSignalLog = (filters: LogFilters = {}) =>
  useQuery({ queryKey: ["logs", "signals", filters], queryFn: () => logsApi.signals(filters) });

export const useAuditLog = (filters: LogFilters = {}) =>
  useQuery({ queryKey: ["logs", "audit", filters], queryFn: () => logsApi.audit(filters) });

// --- Gate, regime score, sizing, bands, flags ---

/** The master gate (CLEAR TO TRADE / BLOCKED). Re-checked every 5 minutes. */
export const useMasterGate = () =>
  useQuery<MasterGate>({
    queryKey: ["gate"],
    queryFn: () => gateApi.master(),
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
    retry: 1,
  });

export const useGateCheck = () =>
  useMutation<GateData, Error, GateCheckRequest>({
    mutationFn: (body) => gateApi.check(body),
    onError: withApiErrorLogging("gate.check", "Could not check the gate"),
  });

export const useRegimeScore = () =>
  useQuery<RegimeScoreData>({
    queryKey: ["regime", "score"],
    queryFn: () => regimeApi.score(),
    staleTime: 5 * 60_000,
    refetchInterval: 5 * 60_000,
    refetchIntervalInBackground: false,
  });

export const useRegimeHistory = (limit = 30) =>
  useQuery<RegimeHistoryRow[]>({
    queryKey: ["regime", "history", limit],
    queryFn: () => regimeApi.history(limit),
    staleTime: 5 * 60_000,
    refetchInterval: 5 * 60_000,
    refetchIntervalInBackground: false,
  });

export const useSizing = () =>
  useMutation<SizingResult, Error, SizingRequest>({
    mutationFn: (body) => sizingApi.calculate(body),
    onError: withApiErrorLogging("sizing.calculate", "Could not calculate the size"),
  });

export const useBands = () =>
  useQuery<BandUsage[]>({ queryKey: ["portfolio", "bands"], queryFn: () => portfolioApi.bands() });

export const useTickerAnalysis = (symbol: string) =>
  useQuery<TickerAnalysis>({
    queryKey: ["analysis", symbol],
    queryFn: () => analysisApi.get(symbol),
    enabled: !!symbol,
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
    refetchIntervalInBackground: false,
    // A bad or unknown symbol will not get better by asking again.
    retry: (failures, error) => {
      const status = (error as { response?: { status?: number } }).response?.status;
      return status !== 404 && status !== 422 && failures < 1;
    },
  });

export const useCompanyNames = () =>
  useQuery<Record<string, string>>({
    queryKey: ["company-names"],
    queryFn: () => symbolsApi.names(),
    refetchOnMount: true, // rarely changes
    staleTime: 60 * 60_000,
  });

export const useSymbolFlags = () =>
  useQuery<Record<string, SymbolFlag>>({
    queryKey: ["symbol-flags"],
    queryFn: () => symbolsApi.flags(),
  });

export const useSetSymbolFlag = () => {
  const qc = useQueryClient();
  return useMutation<unknown, Error, { symbol: string; news_flag: boolean }>({
    mutationFn: ({ symbol, news_flag }) => symbolsApi.setFlag(symbol, news_flag),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["symbol-flags"] });
      qc.invalidateQueries({ queryKey: ["gate"] });
      qc.invalidateQueries({ queryKey: ["logs"] });
    },
    onError: withApiErrorToast("symbols.flag", "Could not update the flag"),
  });
};

// --- Alerts, picks, dashboard ---

/** Open positions rated by severity. Re-fetched every 2 minutes. */
export const useExitAlerts = (minSeverity: Severity = "watch") =>
  useQuery<ExitAlertsData>({
    queryKey: ["alerts", "exits", minSeverity],
    queryFn: () => alertsApi.exits(minSeverity),
    staleTime: 60_000,
    refetchInterval: 2 * 60_000,
  });

/** Acknowledge several alert reasons for one position in order (BR-096). */
export const useAckAlerts = () => {
  const qc = useQueryClient();
  return useMutation<void, Error, AckRequest[]>({
    mutationFn: async (items) => {
      for (const item of items) await alertsApi.ack(item);
    },
    onSuccess: () => {
      for (const key of ["alerts", "dashboard", "gate", "logs"]) qc.invalidateQueries({ queryKey: [key] });
    },
    onError: withApiErrorLogging("alerts.ack", "Could not acknowledge the alert"),
  });
};

export const useAlertHistory = (limit = 10) =>
  useQuery({ queryKey: ["alerts", "acks", limit], queryFn: () => alertsApi.acks({ limit }) });

export const usePicks = (weekOf?: string, enabled = true) =>
  useQuery({ queryKey: ["picks", weekOf ?? "latest"], queryFn: () => picksApi.list(weekOf), enabled });

export const useDailyPicks = (enabled = true) =>
  useQuery({ queryKey: ["daily-picks"], queryFn: () => dailyPicksApi.list(), enabled });

/** The latest picks of one list, for pages that serve both. */
export const useListPicks = (list: PickList) => {
  const weekly = usePicks(undefined, list === "weekly");
  const daily = useDailyPicks(list === "daily");
  return list === "daily" ? daily : weekly;
};

export const usePaperReport = (list: PickList = "weekly") =>
  useQuery({ queryKey: ["paper", "report", list], queryFn: () => paperApi.report(list) });

export const usePaperHistory = (list: PickList = "weekly", days = 30) =>
  useQuery({
    queryKey: ["paper", "history", list, list === "daily" ? days : 0],
    queryFn: () => paperApi.history(list, days),
  });

export const useDashboardSummary = () =>
  useQuery<DashboardSummary>({
    queryKey: ["dashboard", "summary"],
    queryFn: () => dashboardApi.summary(),
    staleTime: 60_000,
    refetchInterval: 2 * 60_000,
  });

export const useOpenTrades = () =>
  useQuery({
    queryKey: ["trades", "open"],
    queryFn: () => tradesApi.listAll({ status: "open", sort: "entry_date", limit: 200 }),
  });

export const useAcceptDisclaimer = () => {
  const qc = useQueryClient();
  return useMutation<UserSettings, Error, void>({
    mutationFn: () => settingsApi.acceptDisclaimer(),
    onSuccess: (data) => qc.setQueryData(["settings"], data),
    onError: withApiErrorLogging("settings.disclaimer", "Could not save your acceptance"),
  });
};

// --- Phase 4: analytics ---

export const usePortfolioRisk = () =>
  useQuery({
    queryKey: ["risk"],
    queryFn: () => analyticsApi.risk(),
    staleTime: 60_000,
    refetchInterval: 2 * 60_000,
  });

export const useRunScenario = () =>
  useMutation<ScenarioResult, Error, ScenarioParams>({
    mutationFn: (body) => analyticsApi.runScenario(body),
    onError: withApiErrorLogging("scenario.run", "Could not run the scenario"),
  });

export const useScenarios = () =>
  useQuery<SavedScenario[]>({ queryKey: ["scenarios"], queryFn: () => analyticsApi.scenarios() });

export const useSaveScenario = () => {
  const qc = useQueryClient();
  return useMutation<SavedScenario, Error, ScenarioParams & { name: string }>({
    mutationFn: (body) => analyticsApi.saveScenario(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenarios"] }),
    onError: withApiErrorLogging("scenario.save", "Could not save the scenario"),
  });
};

export const useDeleteScenario = () => {
  const qc = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: (id) => analyticsApi.deleteScenario(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scenarios"] }),
    onError: withApiErrorToast("scenario.delete", "Could not delete the scenario"),
  });
};

export const useStrategyMatrix = (layer?: string, band?: string) =>
  useQuery({
    queryKey: ["matrix", layer ?? "", band ?? ""],
    queryFn: () => analyticsApi.matrix({ layer: layer || undefined, band: band || undefined }),
    staleTime: 60_000,
  });

export const useOptionChain = (symbol: string, expiry?: string) =>
  useQuery({
    queryKey: ["chain", symbol, expiry ?? ""],
    queryFn: () => analyticsApi.chain(symbol, expiry),
    enabled: symbol.trim().length > 0,
    staleTime: 60_000,
    retry: 0,
  });

export const useCalibration = () =>
  useQuery({ queryKey: ["calibration"], queryFn: () => analyticsApi.calibration() });

export const useTriggerPipeline = () =>
  useMutation({
    mutationFn: (job: "alpha-daily" | "weekly-picks" | "daily-picks") => pipelineApi.trigger(job),
  });
