export type DeviceState = "UP" | "DOWN" | "UNKNOWN";
export type OverallState = DeviceState | "WARNING";
export type NotificationPosition = "left" | "right";
export type HistoryRange = "1h" | "6h" | "24h";
export type EventPeriod = "24h" | "7d" | "30d" | "all";

export interface Device {
  id: string;
  name: string;
  ip: string;
  current_status: DeviceState;
  latency_ms: number | null;
  packet_loss: number | null;
  last_check: string | null;
  last_success: string | null;
  consecutive_failures: number;
  category?: string;
  ping_enabled: boolean;
  ping_interval_seconds: number;
  notifications_enabled: boolean;
}

export interface LinkTestSample {
  sequence: number;
  latency_ms: number | null;
}

export type PacketLossTestResult =
  | {
      available: true;
      sample_count: number;
      received_count: number;
      packet_loss_percent: number;
      average_latency_ms: number | null;
      minimum_latency_ms: number | null;
      maximum_latency_ms: number | null;
      samples: LinkTestSample[];
      timed_out: boolean;
    }
  | {
      available: false;
      error: string;
      timed_out: boolean;
    };

export interface LinkTestResponse {
  packet_loss: PacketLossTestResult;
}

export interface StatusResponse {
  monitoring: boolean;
  monitoring_enabled: boolean;
  notification_position: NotificationPosition;
  server_time: string;
  overall_status: OverallState;
  diagnosis: string;
  devices: Device[];
}

export interface SummaryEvent {
  device_id: string;
  device_name: string;
  event_type: "UP" | "DOWN";
  started_at: string;
  ended_at: string | null;
  duration_seconds: number | null;
}

export interface SummaryResponse {
  daily_uptime_percent: number | null;
  monthly_uptime_percent: number | null;
  daily_disconnections: number;
  daily_observed_seconds: number;
  daily_interruption_seconds: number;
  last_event: SummaryEvent | null;
  devices: Record<
    string,
    {
      daily_uptime_percent: number | null;
      monthly_uptime_percent: number | null;
    }
  >;
}

export interface HistoryPoint {
  bucket: number;
  timestamp: string;
  device_id: string;
  latency_ms: number | null;
  status: DeviceState;
}

export interface HistoryResponse {
  range_seconds: number;
  bucket_seconds: number;
  series: HistoryPoint[];
}

export interface MonitoringEvent {
  id: number;
  device_id: string;
  device_name: string;
  ip: string;
  event_type: "UP" | "DOWN";
  started_at: string;
  ended_at: string | null;
  duration_seconds: number | null;
}

export interface EventsResponse {
  events: MonitoringEvent[];
  page: number;
  per_page: number;
  pages: number;
  total: number;
}

export interface OfflineNotification {
  id: number;
  name: string;
  ip: string;
}

export interface ChartSeries {
  device: Device;
  color: string;
  timestamps: string[];
  values: (number | null)[];
  states: (0 | 1 | null)[];
}

export interface SettingsResponse {
  notification_position: NotificationPosition;
  monitoring_enabled: boolean;
  default_ping_interval_seconds: number;
}

export interface MonitoringUpdateResponse {
  enabled: boolean;
  monitoring: boolean;
}
