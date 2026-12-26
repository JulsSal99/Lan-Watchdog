import type { NotificationPosition, OfflineNotification } from "../models/dashboard";

interface OfflineNotificationsProps {
  notifications: OfflineNotification[];
  position: NotificationPosition;
  onDismiss: (id: number) => void;
}

export default function OfflineNotifications({
  notifications,
  position,
  onDismiss
}: OfflineNotificationsProps) {
  if (!notifications.length) return null;
  return (
    <aside className={`offline-notifications ${position}`} aria-live="assertive">
      {notifications.map((notification) => (
        <div className="offline-toast" role="alert" key={notification.id}>
          <span className="status-dot down" aria-hidden="true" />
          <div>
            <strong>Dispositivo offline</strong>
            <span>{notification.name}</span>
            <small>{notification.ip}</small>
          </div>
          <button
            type="button"
            aria-label={`Chiudi avviso per ${notification.name}`}
            onClick={() => onDismiss(notification.id)}
          >
            ×
          </button>
        </div>
      ))}
    </aside>
  );
}
