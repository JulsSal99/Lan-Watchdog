import DeviceCard from "../DeviceCard.jsx";

export default function DeviceSection({ devices }) {
  return (
    <section aria-labelledby="devicesTitle">
      <div className="section-heading">
        <div><p className="eyebrow">ENDPOINT</p><h2 id="devicesTitle">Dispositivi monitorati</h2></div>
        <span className="refresh-note">Aggiornamento ogni 5 secondi</span>
      </div>
      <div className="device-grid">
        {devices.map((device, index) => (
          <DeviceCard key={device.id} device={device} index={index} />
        ))}
        {!devices.length && [0, 1, 2, 3].map((placeholder) => (
          <article className="device-card placeholder" key={placeholder}>
            <div className="device-card-top"><span className="skeleton" /><span className="skeleton short" /></div>
            <div className="skeleton metric" />
            <div className="skeleton line" />
          </article>
        ))}
      </div>
    </section>
  );
}
