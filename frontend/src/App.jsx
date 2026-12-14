
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle,
  Moon,
  Radio,
  RefreshCw,
  Wifi,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";

import "./App.css";

const API_URL = "http://127.0.0.1:8000";
const PAGE_SIZE = 10;

function StatCard({ title, value, icon: Icon, color }) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${color}`}>
        <Icon size={22} />
      </div>
      <p>{title}</p>
      <h2>{value ?? "—"}</h2>
    </div>
  );
}

function formatTimestamp(timestamp) {
  return new Date(timestamp).toLocaleString("en-IN", {
    timeZone: "UTC",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function App() {
  const [summary, setSummary] = useState(null);
  const [incidents, setIncidents] = useState([]);
  const [suspects, setSuspects] = useState([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [heatmapData, setHeatmapData] = useState(null);
  const [heatmapLoading, setHeatmapLoading] = useState(false);
  const [heatmapError, setHeatmapError] = useState("");
  const [heatmapVendor, setHeatmapVendor] = useState("all");
  const [heatmapOffset, setHeatmapOffset] = useState(0);

  const fetchDashboardData = useCallback(async () => {
    try {
      setLoading(true);
      setError("");

      const [summaryResponse, incidentResponse, suspectResponse] =
        await Promise.all([
          fetch(`${API_URL}/api/summary`),
          fetch(`${API_URL}/api/incidents`),
          fetch(`${API_URL}/api/sleeping-cells`),
        ]);

      if (
        !summaryResponse.ok ||
        !incidentResponse.ok ||
        !suspectResponse.ok
      ) {
        throw new Error("Unable to load dashboard data.");
      }

      const [summaryData, incidentData, suspectData] =
        await Promise.all([
          summaryResponse.json(),
          incidentResponse.json(),
          suspectResponse.json(),
        ]);

      setSummary(summaryData);
      setIncidents(Array.isArray(incidentData) ? incidentData : []);
      setSuspects(Array.isArray(suspectData) ? suspectData : []);
    } catch (err) {
      setError(err.message || "Could not connect to the backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchHeatmapData = useCallback(async () => {
    try {
      setHeatmapLoading(true);
      setHeatmapError("");

      const params = new URLSearchParams({
        vendor: heatmapVendor,
        limit: String(PAGE_SIZE),
        offset: String(heatmapOffset),
      });

      const response = await fetch(
        `${API_URL}/api/heatmap?${params.toString()}`
      );

      if (!response.ok) {
        throw new Error("Unable to load heatmap data.");
      }

      const data = await response.json();

      // The backend returns cell rows in "matrix", not "cells".
      if (!Array.isArray(data.matrix)) {
        throw new Error("Unexpected heatmap response: matrix is missing.");
      }

      setHeatmapData(data);
    } catch (err) {
      setHeatmapError(err.message || "Could not load heatmap.");
      setHeatmapData(null);
    } finally {
      setHeatmapLoading(false);
    }
  }, [heatmapVendor, heatmapOffset]);

  useEffect(() => {
    fetchDashboardData();
  }, [fetchDashboardData]);

  useEffect(() => {
    fetchHeatmapData();
  }, [fetchHeatmapData]);

  function refreshAll() {
    fetchDashboardData();
    fetchHeatmapData();
  }

  function changeVendor(event) {
    setHeatmapVendor(event.target.value);
    setHeatmapOffset(0);
  }

  function previousPage() {
    setHeatmapOffset((current) => Math.max(0, current - PAGE_SIZE));
  }

  function nextPage() {
    if (
      heatmapData &&
      heatmapOffset + PAGE_SIZE < heatmapData.total_cells
    ) {
      setHeatmapOffset((current) => current + PAGE_SIZE);
    }
  }

  if (loading) {
    return (
      <div className="loading-screen">
        <RefreshCw className="spin" size={30} />
        <p>Loading network operations...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="loading-screen">
        <AlertTriangle size={30} />
        <p>{error}</p>
        <button className="refresh-button" onClick={fetchDashboardData}>
          <RefreshCw size={16} /> Retry
        </button>
      </div>
    );
  }

  const heatmapRows = heatmapData?.matrix ?? [];
  const timestamps = heatmapData?.timestamps ?? [];
  const totalCells = heatmapData?.total_cells ?? 0;
  const firstCellNumber = totalCells === 0 ? 0 : heatmapOffset + 1;
  const lastCellNumber = Math.min(
    heatmapOffset + heatmapRows.length,
    totalCells
  );

  return (
    <div className="dashboard">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Radio size={24} />
          </div>
          <div>
            <h2>NightWatch</h2>
            <span>NETWORK OPERATIONS</span>
          </div>
        </div>

        <nav>
          <a className="active" href="#overview">
            <Activity size={18} /> Overview
          </a>
          <a href="#incidents">
            <AlertTriangle size={18} /> Incidents
          </a>
          <a href="#heatmap">
            <Wifi size={18} /> Cell Heatmap
          </a>
          <a href="#sleeping">
            <Moon size={18} /> Sleeping Cells
          </a>
        </nav>

        <div className="sidebar-footer">
          <CheckCircle size={16} />
          <span>Backend connected</span>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <h1>Network Operations Center</h1>
            <p>Night shift handover dashboard</p>
          </div>

          <button className="refresh-button" onClick={refreshAll}>
            <RefreshCw size={16} /> Refresh
          </button>
        </header>

        <section id="overview">
          <div className="section-heading">
            <h2>Network Overview</h2>
            <span className="live-status">
              <span className="status-dot"></span>
              API Connected
            </span>
          </div>

          <div className="stats-grid">
            <StatCard
              title="Total Incidents"
              value={summary?.total_incidents}
              icon={Activity}
              color="blue"
            />
            <StatCard
              title="Unplanned Incidents"
              value={summary?.unplanned_incidents}
              icon={AlertTriangle}
              color="red"
            />
            <StatCard
              title="Planned Incidents"
              value={summary?.planned_incidents}
              icon={CheckCircle}
              color="green"
            />
            <StatCard
              title="Sleeping Cell Suspects"
              value={summary?.sleeping_cell_suspects}
              icon={Moon}
              color="orange"
            />
          </div>
        </section>

        <section id="incidents" className="panel">
          <div className="panel-heading">
            <div>
              <h2>Recent Network Incidents</h2>
              <p>Detected site-level outages</p>
            </div>
            <span className="record-count">
              {incidents.length} records
            </span>
          </div>

          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Site ID</th>
                  <th>Start Time (UTC)</th>
                  <th>Duration</th>
                  <th>Affected Cells</th>
                  <th>Type</th>
                </tr>
              </thead>
              <tbody>
                {incidents.slice(0, 10).map((incident, index) => (
                  <tr key={`${incident.site_id}-${index}`}>
                    <td className="site-id">{incident.site_id}</td>
                    <td>{formatTimestamp(incident.start_utc)}</td>
                    <td>{incident.duration_minutes} min</td>
                    <td>{incident.affected_cells}</td>
                    <td>
                      <span
                        className={`status-badge ${incident.classification}`}
                      >
                        {incident.classification}
                      </span>
                    </td>
                  </tr>
                ))}
                {incidents.length === 0 && (
                  <tr>
                    <td colSpan="5" className="empty-state">
                      No incidents found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <section id="heatmap" className="panel">
          <div className="panel-heading heatmap-heading">
            <div>
              <h2>Cell Availability Heatmap</h2>
              <p>Cell availability across five-minute intervals (UTC)</p>
            </div>

            <select
              className="vendor-select"
              value={heatmapVendor}
              onChange={changeVendor}
            >
              <option value="all">All Vendors</option>
              <option value="ALPHA">ALPHA</option>
              <option value="BRAVO">BRAVO</option>
              <option value="CHARLIE">CHARLIE</option>
            </select>
          </div>

          <div className="heatmap-legend">
            <span><i className="legend-box available"></i> Available</span>
            <span><i className="legend-box down"></i> Down</span>
            <span><i className="legend-box missing"></i> Missing data</span>
          </div>

          {heatmapLoading && (
            <div className="heatmap-message">
              <RefreshCw className="spin" size={18} />
              Loading heatmap...
            </div>
          )}

          {heatmapError && (
            <div className="error-message">{heatmapError}</div>
          )}

          {!heatmapLoading && !heatmapError && (
            <>
              <div className="heatmap-summary">
                Showing {firstCellNumber}–{lastCellNumber} of {totalCells} cells
              </div>

              {heatmapRows.length > 0 ? (
                <div className="heatmap-scroll">
                  <div className="heatmap-grid">
                    <div className="heatmap-header">
                      <div className="cell-label header-cell">Cell ID</div>
                      <div className="heatmap-timeline">
                        {timestamps.map((timestamp, index) => (
                          <div className="time-label" key={timestamp}>
                            {index % 12 === 0
                              ? new Date(timestamp).toLocaleTimeString(
                                  "en-GB",
                                  {
                                    timeZone: "UTC",
                                    hour: "2-digit",
                                    minute: "2-digit",
                                  }
                                )
                              : ""}
                          </div>
                        ))}
                      </div>
                    </div>

                    {heatmapRows.map((cell) => (
                      <div className="heatmap-row" key={cell.cell_id}>
                        <div className="cell-label">
                          <strong>{cell.cell_id}</strong>
                          <span>{cell.vendor}</span>
                        </div>

                        <div className="heatmap-values">
                          {(cell.values ?? []).map((value, index) => {
                            const status =
                              value === 1
                                ? "available"
                                : value === 0
                                ? "down"
                                : "missing";

                            return (
                              <div
                                key={`${cell.cell_id}-${index}`}
                                className={`heatmap-cell ${status}`}
                                title={`${cell.cell_id} | ${
                                  timestamps[index]
                                    ? formatTimestamp(timestamps[index])
                                    : "Unknown time"
                                } | ${
                                  status === "available"
                                    ? "Available"
                                    : status === "down"
                                    ? "Down"
                                    : "Missing data"
                                }`}
                              />
                            );
                          })}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="empty-state">
                  No cells found for this vendor.
                </div>
              )}

              <div className="pagination">
                <button
                  onClick={previousPage}
                  disabled={heatmapOffset === 0}
                >
                  <ChevronLeft size={16} /> Previous
                </button>

                <span>
                  Page {Math.floor(heatmapOffset / PAGE_SIZE) + 1} of{" "}
                  {Math.max(1, Math.ceil(totalCells / PAGE_SIZE))}
                </span>

                <button
                  onClick={nextPage}
                  disabled={heatmapOffset + PAGE_SIZE >= totalCells}
                >
                  Next <ChevronRight size={16} />
                </button>
              </div>
            </>
          )}
        </section>

        <section id="sleeping" className="panel">
          <div className="panel-heading">
            <div>
              <h2>Sleeping Cell Detection</h2>
              <p>Cells showing abnormal traffic patterns</p>
            </div>
            <span className="record-count">
              {suspects.length} suspects
            </span>
          </div>

          <div className="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Cell ID</th>
                  <th>Site ID</th>
                  <th>Vendor</th>
                  <th>Zero Traffic</th>
                  <th>Longest Streak</th>
                  <th>Zero RRC</th>
                  <th>Average PRB</th>
                </tr>
              </thead>
              <tbody>
                {suspects.slice(0, 10).map((cell) => (
                  <tr key={cell.cell_id}>
                    <td className="site-id">{cell.cell_id}</td>
                    <td>{cell.site_id}</td>
                    <td>{cell.vendor}</td>
                    <td>{cell.zero_traffic_percentage}%</td>
                    <td>{cell.max_zero_streak} intervals</td>
                    <td>{cell.zero_rrc_percentage}%</td>
                    <td>{cell.average_prb_util}%</td>
                  </tr>
                ))}
                {suspects.length === 0 && (
                  <tr>
                    <td colSpan="7" className="empty-state">
                      No sleeping cell suspects found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <footer>
          NightWatch · Network Monitoring and Shift Handover
        </footer>
      </main>
    </div>
  );
}

export default App;





// import { useEffect, useState } from "react";
// import {
//   Activity,
//   AlertTriangle,
//   CheckCircle,
//   Moon,
//   Radio,
//   RefreshCw,
//   Wifi,
// } from "lucide-react";

// import "./App.css";

// const API_URL = "http://127.0.0.1:8000";

// function App() {
//   const [summary, setSummary] = useState(null);
//   const [incidents, setIncidents] = useState([]);
//   const [suspects, setSuspects] = useState([]);
//   const [loading, setLoading] = useState(true);
//   const [error, setError] = useState("");

//   async function fetchDashboardData() {
//     try {
//       setLoading(true);
//       setError("");

//       const [summaryResponse, incidentResponse, suspectResponse] =
//         await Promise.all([
//           fetch(`${API_URL}/api/summary`),
//           fetch(`${API_URL}/api/incidents`),
//           fetch(`${API_URL}/api/sleeping-cells`),
//         ]);

//       if (
        // !summaryResponse.ok ||
        // !incidentResponse.ok ||
        // !suspectResponse.ok
//       ) {
//         throw new Error("Unable to load dashboard data.");
//       }

//       const summaryData = await summaryResponse.json();
//       const incidentData = await incidentResponse.json();
//       const suspectData = await suspectResponse.json();

//       setSummary(summaryData);
//       setIncidents(incidentData);
//       setSuspects(suspectData);
//     } catch (err) {
//       setError(err.message);
//     } finally {
//       setLoading(false);
//     }
//   }

//   useEffect(() => {
//     fetchDashboardData();
//   }, []);

//   const StatCard = ({ title, value, icon: Icon, color }) => (
//     <div className="stat-card">
//       <div className={`stat-icon ${color}`}>
//         <Icon size={22} />
//       </div>
//       <p>{title}</p>
//       <h2>{value ?? "—"}</h2>
//     </div>
//   );

//   if (loading) {
//     return (
//       <div className="loading-screen">
//         <RefreshCw className="spin" size={30} />
//         <p>Loading network operations...</p>
//       </div>
//     );
//   }

//   if (error) {
//     return (
//       <div className="loading-screen">
//         <AlertTriangle size={30} />
//         <p>{error}</p>
//         <button onClick={fetchDashboardData}>Retry</button>
//       </div>
//     );
//   }

//   return (
//     <div className="dashboard">
//       <aside className="sidebar">
//         <div className="brand">
//           <div className="brand-icon">
//             <Radio size={24} />
//           </div>
//           <div>
//             <h2>NightWatch</h2>
//             <span>NETWORK OPERATIONS</span>
//           </div>
//         </div>

//         <nav>
//           <a className="active" href="#overview">
//             <Activity size={18} /> Overview
//           </a>
//           <a href="#incidents">
//             <AlertTriangle size={18} /> Incidents
//           </a>
//           <a href="#heatmap">
//             <Wifi size={18} /> Cell Heatmap
//           </a>
//           <a href="#sleeping">
//             <Moon size={18} /> Sleeping Cells
//           </a>
//         </nav>

//         <div className="sidebar-footer">
//           <CheckCircle size={16} />
//           <span>Backend connected</span>
//         </div>
//       </aside>

//       <main className="main-content">
//         <header className="topbar">
//           <div>
//             <h1>Network Operations Center</h1>
//             <p>Night shift handover dashboard</p>
//           </div>

//           <button className="refresh-button" onClick={fetchDashboardData}>
//             <RefreshCw size={16} /> Refresh
//           </button>
//         </header>

//         <section id="overview">
//           <div className="section-heading">
//             <h2>Network Overview</h2>
//             <span className="live-status">
//               <span className="status-dot"></span>
//               API Connected
//             </span>
//           </div>

//           <div className="stats-grid">
//             <StatCard
//               title="Total Incidents"
//               value={summary?.total_incidents}
//               icon={Activity}
//               color="blue"
//             />

//             <StatCard
//               title="Unplanned Incidents"
//               value={summary?.unplanned_incidents}
//               icon={AlertTriangle}
//               color="red"
//             />

//             <StatCard
//               title="Planned Incidents"
//               value={summary?.planned_incidents}
//               icon={CheckCircle}
//               color="green"
//             />

//             <StatCard
//               title="Sleeping Cell Suspects"
//               value={summary?.sleeping_cell_suspects}
//               icon={Moon}
//               color="orange"
//             />
//           </div>
//         </section>

//         <section id="incidents" className="panel">
//           <div className="panel-heading">
//             <div>
//               <h2>Recent Network Incidents</h2>
//               <p>Detected site-level outages</p>
//             </div>
//             <span className="record-count">
//               {incidents.length} records
//             </span>
//           </div>

//           <div className="table-wrapper">
//             <table>
//               <thead>
//                 <tr>
//                   <th>Site ID</th>
//                   <th>Start Time (UTC)</th>
//                   <th>Duration</th>
//                   <th>Affected Cells</th>
//                   <th>Type</th>
//                 </tr>
//               </thead>

//               <tbody>
//                 {incidents.slice(0, 10).map((incident, index) => (
//                   <tr key={`${incident.site_id}-${index}`}>
//                     <td className="site-id">{incident.site_id}</td>
//                     <td>
//                       {new Date(incident.start_utc).toLocaleString()}
//                     </td>
//                     <td>{incident.duration_minutes} min</td>
//                     <td>{incident.affected_cells}</td>
//                     <td>
//                       <span
//                         className={`status-badge ${incident.classification}`}
//                       >
//                         {incident.classification}
//                       </span>
//                     </td>
//                   </tr>
//                 ))}
//               </tbody>
//             </table>
//           </div>
//         </section>

//         <section id="sleeping" className="panel">
//           <div className="panel-heading">
//             <div>
//               <h2>Sleeping Cell Detection</h2>
//               <p>Cells showing abnormal traffic patterns</p>
//             </div>
//             <span className="record-count">
//               {suspects.length} suspects
//             </span>
//           </div>

//           <div className="table-wrapper">
//             <table>
//               <thead>
//                 <tr>
//                   <th>Cell ID</th>
//                   <th>Site ID</th>
//                   <th>Vendor</th>
//                   <th>Zero Traffic</th>
//                   <th>Longest Streak</th>
//                   <th>Zero RRC</th>
//                   <th>Average PRB</th>
//                 </tr>
//               </thead>

//               <tbody>
//                 {suspects.slice(0, 10).map((cell) => (
//                   <tr key={cell.cell_id}>
//                     <td className="site-id">{cell.cell_id}</td>
//                     <td>{cell.site_id}</td>
//                     <td>{cell.vendor}</td>
//                     <td>{cell.zero_traffic_percentage}%</td>
//                     <td>{cell.max_zero_streak} intervals</td>
//                     <td>{cell.zero_rrc_percentage}%</td>
//                     <td>{cell.average_prb_util}%</td>
//                   </tr>
//                 ))}
//               </tbody>
//             </table>
//           </div>
//         </section>

//         <section id="heatmap" className="panel heatmap-placeholder">
//           <h2>Cell Availability Heatmap</h2>
//           <p>
//             The next development step will add an interactive
//             cell-by-time availability heatmap.
//           </p>
//         </section>

//         <footer>
//           NightWatch · Network Monitoring and Shift Handover
//         </footer>
//       </main>
//     </div>
//   );
// }

// export default App;
