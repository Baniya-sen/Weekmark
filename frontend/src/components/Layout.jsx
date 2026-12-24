import { Link } from "react-router-dom";

export default function Layout({ title, subtitle, links = [], children }) {
  return (
    <div className="shell">
      <aside>
        <h2>Every week of work, signed off by the right person.</h2>
        <div className="week" aria-hidden="true">
          <div className="day">
            <i style={{ height: 110 }} />
            <i style={{ height: 60 }} />
            Mon
          </div>
          <div className="day">
            <i style={{ height: 170 }} />
            Tue
          </div>
          <div className="day">
            <i style={{ height: 80 }} />
            <i style={{ height: 100 }} />
            Wed
          </div>
          <div className="day">
            <i style={{ height: 140 }} />
            <i style={{ height: 40 }} />
            Thu
          </div>
          <div className="day">
            <i style={{ height: 120 }} />
            Fri
          </div>
          <div className="stamp">Approved</div>
        </div>
      </aside>

      <main>
        <div className="box">
          {title && <h1>{title}</h1>}
          {subtitle && <p className="sub">{subtitle}</p>}
          {children}
          {links.length > 0 && (
            <nav>
              {links.map(([to, label]) => (
                <Link key={to} to={to}>
                  {label}
                </Link>
              ))}
            </nav>
          )}
        </div>
      </main>
    </div>
  );
}
