export default function OfflineNotifications({
  notifications,
  position,
  onDismiss
}) {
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
