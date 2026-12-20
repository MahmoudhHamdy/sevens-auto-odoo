import { Component, onMounted, onWillStart, onWillUnmount, proxy, signal, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { CALM, CarPicture, CountUp, InsightPicture } from "./pictures";

const DARK = cookie.get("color_scheme") === "dark";
const COLORS = DARK
    ? { blue: "#338ced", orange: "#e76624", red: "#eb6263", gray: "#6f6f6f", ink: "#efefef",
        muted: "#9c9c9c", grid: "#303030", axis: "#474747", surface: "#262a36" }
    : { blue: "#257de0", orange: "#f47230", red: "#ec4647", gray: "#b3b3b3", ink: "#191919",
        muted: "#666666", grid: "#e7e7e7", axis: "#c2c2c2", surface: "#ffffff" };
const FONT = { family: 'system-ui, -apple-system, "Segoe UI", sans-serif', size: 12 };

const ADVICE = {
    sell_first: { label: _t("Sell first"), icon: "warning", cls: "text-bg-danger" },
    raise_price: { label: _t("Review price"), icon: "arrow_upward", cls: "text-bg-primary" },
    buy_more: { label: _t("Buy more"), icon: "add", cls: "text-bg-success" },
    keep_few: { label: _t("Keep few"), icon: "remove", cls: "text-bg-warning" },
};
const BANDS = { high: _t("Holds value"), medium: _t("Average"), low: _t("Loses value fast") };

const ENDS = 9; // models shown on each side of the price chart

/** Marks appear one after the other, only when a chart is first drawn. */
const ENTER = CALM
    ? false
    : {
          duration: 800,
          easing: "easeOutQuart",
          delay: (ctx) => (ctx.type === "data" && ctx.mode === "default" ? ctx.dataIndex * 35 : 0),
      };

const signed = (v) => `${v > 0 ? "+" : ""}${v.toFixed(0)}%`;

/** Writes one value at the tip of each bar of the first dataset. */
const barLabels = {
    id: "sevensBarLabels",
    afterDatasetsDraw(chart) {
        const { ctx } = chart;
        ctx.save();
        ctx.font = `${FONT.size}px ${FONT.family}`;
        ctx.fillStyle = COLORS.ink;
        ctx.textBaseline = "middle";
        chart.getDatasetMeta(0).data.forEach((bar, i) => {
            const value = chart.data.datasets[0].data[i];
            ctx.textAlign = value < 0 ? "right" : "left";
            ctx.fillText(signed(value), bar.x + (value < 0 ? -6 : 6), bar.y);
        });
        ctx.restore();
    },
};

/** Names the highlighted points and draws our average on the scatter. */
function scatterNotes(average) {
    return {
        id: "sevensScatterNotes",
        beforeDatasetsDraw(chart) {
            const { ctx, chartArea: a, scales } = chart;
            const y = scales.y.getPixelForValue(average);
            ctx.save();
            ctx.strokeStyle = COLORS.muted;
            ctx.lineWidth = 1.5;
            ctx.setLineDash([6, 4]);
            ctx.beginPath();
            ctx.moveTo(a.left, y);
            ctx.lineTo(a.right, y);
            ctx.stroke();
            ctx.font = `${FONT.size}px ${FONT.family}`;
            ctx.fillStyle = COLORS.muted;
            ctx.textAlign = "left";
            ctx.textBaseline = "bottom";
            ctx.fillText(_t("Our average: %s days", average.toFixed(0)), a.left + 6, y - 4);
            ctx.restore();
        },
        afterDatasetsDraw(chart) {
            const { ctx, chartArea: a, scales } = chart;
            const line = scales.y.getPixelForValue(average);
            ctx.save();
            ctx.font = `${FONT.size}px ${FONT.family}`;
            ctx.fillStyle = COLORS.ink;
            ctx.textBaseline = "middle";
            // every point blocks its own area, so no name is written over a dot
            const used = chart.data.datasets.flatMap((_, d) =>
                chart.isDatasetVisible(d)
                    ? chart.getDatasetMeta(d).data.map((p) => ({ x: p.x - 7, y: p.y, width: 14 }))
                    : []
            );
            chart.data.datasets.forEach((dataset, d) => {
                if (!dataset.named || !chart.isDatasetVisible(d)) {
                    return;
                }
                chart.getDatasetMeta(d).data.forEach((point, i) => {
                    const text = dataset.data[i].name;
                    const width = ctx.measureText(text).width;
                    // right of the point, then left, below and above
                    const spot = [
                        [point.x + 10, point.y],
                        [point.x - 10 - width, point.y],
                        [point.x - width / 2, point.y + 16],
                        [point.x - width / 2, point.y - 16],
                    ].find(
                        ([x, y]) =>
                            x >= a.left &&
                            x + width <= a.right &&
                            Math.abs(line - y) > 9 &&
                            !used.some((u) => Math.abs(u.y - y) < 14 && x < u.x + u.width && u.x < x + width)
                    );
                    // a name with no free spot stays in the tooltip and the table
                    if (spot) {
                        used.push({ x: spot[0], y: spot[1], width });
                        ctx.fillText(text, ...spot);
                    }
                });
            });
            ctx.restore();
        },
    };
}

export class MarketChart extends Component {
    static template = "sevens_auto.MarketChart";
    props = useProps({ config: t.object(), height: t.number(), label: t.string() });
    chart = useChart(() => this.props.config);
    box = signal.ref();
    state = proxy({ seen: CALM });

    setup() {
        // draw the chart when the user reaches it, so its entrance is not missed
        const show = () => (this.state.seen = true);
        const observer = new IntersectionObserver(
            (entries) => entries.some((e) => e.isIntersecting) && show(),
            { threshold: 0.15 }
        );
        let timer;
        onMounted(() => {
            observer.observe(this.box());
            timer = setTimeout(show, 5000); // printing must never miss a chart
        });
        onWillUnmount(() => {
            observer.disconnect();
            clearTimeout(timer);
        });
    }
}

export class MarketDashboard extends Component {
    static template = "sevens_auto.MarketDashboard";
    static components = { CarPicture, CountUp, InsightPicture, MarketChart };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = proxy({ period: "all", branch: "", loading: false, data: null });
        this.periods = [
            ["all", _t("All sales")],
            ["12m", _t("Last 12 months")],
            ["year", _t("This year")],
        ];
        this.request = 0;
        onWillStart(() => this.load());
    }

    async load() {
        const request = ++this.request;
        this.state.loading = true;
        try {
            const data = await this.orm.call("sevens.market.dashboard", "get_data", [
                this.state.period,
                this.state.branch ? parseInt(this.state.branch) : false,
            ]);
            // a slower, older answer must not replace a newer one
            if (request === this.request) {
                this.state.data = data;
            }
        } finally {
            if (request === this.request) {
                this.state.loading = false;
            }
        }
    }

    setFilter(name, value) {
        this.state[name] = value;
        return this.load();
    }

    // --- formatting ---------------------------------------------------
    get data() {
        return this.state.data;
    }
    num(value, digits = 0) {
        return value === false
            ? "–"
            : value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
    }
    money(value) {
        return `${this.num(value)} ${this.data.currency}`;
    }
    gap(value) {
        return value === false ? "–" : `${value > 0 ? "+" : ""}${value.toFixed(1)}%`;
    }
    hasPrice(row) {
        return row.priced >= this.data.min_priced;
    }
    advice(row) {
        return ADVICE[row.advice];
    }
    band(row) {
        return BANDS[row.band] || "–";
    }
    /** The same data keeps the same chart, so a chart only moves for new data. */
    config(name) {
        if (this.configsFor !== this.state.data) {
            this.configsFor = this.state.data;
            this.configs = {};
        }
        return (this.configs[name] ??= this[name]);
    }

    // --- pictures in the tiles ----------------------------------------
    get gaugeStyle() {
        const gap = Math.max(-30, Math.min(30, this.data.kpis.gap));
        return `left: ${50 + (gap / 30) * 48}%`;
    }
    get lanes() {
        const { days_low, days_rest } = this.data.kpis;
        const longest = Math.max(days_low, days_rest, 1);
        return [
            { key: "low", label: _t("Risky"), days: days_low, color: "o_sevens_orange" },
            { key: "rest", label: _t("Others"), days: days_rest, color: "o_sevens_blue" },
        ]
            .filter((l) => l.days !== false)
            .map((l) => ({ ...l, style: `width: ${(100 * l.days) / longest}%` }));
    }
    get takenStyle() {
        const { loss, margin } = this.data.kpis;
        return `width: ${margin > 0 ? Math.min(100, (100 * loss) / margin) : 0}%`;
    }
    /** One picture per car in stock, the old ones first. */
    get lot() {
        return [...this.data.cars]
            .sort((a, b) => b.aged - a.aged)
            .map((c, i) => ({ ...c, style: `animation-delay: ${i * 35}ms` }));
    }
    lossStyle(car) {
        return `width: ${(100 * car.monthly) / Math.max(1, ...this.agedCars.map((c) => c.monthly))}%`;
    }
    get agedCars() {
        return this.data.cars.filter((c) => c.aged).slice(0, 8);
    }

    // --- charts -------------------------------------------------------
    tooltip(callbacks) {
        return { displayColors: false, padding: 10, titleFont: FONT, bodyFont: FONT, callbacks };
    }
    axis(title, extra = {}) {
        return {
            title: { display: Boolean(title), text: title, color: COLORS.muted, font: FONT },
            ticks: { color: COLORS.muted, font: FONT, ...extra.ticks },
            grid: { color: COLORS.grid, drawTicks: false, display: extra.grid !== false },
            border: { color: COLORS.axis },
            ...extra.scale,
        };
    }

    get priceRows() {
        return this.data.models.filter((r) => this.hasPrice(r)).sort((a, b) => a.gap - b.gap);
    }
    /** The models furthest from the market on each side; the table has them all. */
    get priceEnds() {
        const rows = this.priceRows;
        return rows.length > 2 * ENDS ? [...rows.slice(0, ENDS), ...rows.slice(-ENDS)] : rows;
    }
    get priceChart() {
        const rows = this.priceEnds;
        const reach = Math.ceil((Math.max(10, ...rows.map((r) => Math.abs(r.gap))) + 8) / 10) * 10;
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: [{
                    data: rows.map((r) => r.gap),
                    backgroundColor: rows.map((r) => (r.gap < 0 ? COLORS.red : COLORS.blue)),
                    borderRadius: 4,
                    maxBarThickness: 16,
                }],
            },
            options: {
                indexAxis: "y",
                maintainAspectRatio: false,
                animation: ENTER,
                interaction: { mode: "index", axis: "y", intersect: false },
                scales: {
                    x: this.axis(_t("Our price compared with the market price"), {
                        ticks: { callback: (v) => signed(v) },
                        scale: { min: -reach, max: reach },
                    }),
                    y: this.axis("", { grid: false, ticks: { color: COLORS.ink, autoSkip: false } }),
                },
                plugins: {
                    legend: { display: false },
                    tooltip: this.tooltip({
                        label: (item) => {
                            const r = rows[item.dataIndex];
                            return [
                                _t("%s against market", this.gap(r.gap)),
                                _t("Our average: %s", this.money(r.ours / r.priced)),
                                _t("Market average: %s", this.money(r.market / r.priced)),
                                _t("%s sold cars compared", r.priced),
                            ];
                        },
                    }),
                },
            },
            plugins: [barLabels],
        };
    }

    get speedRows() {
        return this.data.models.filter((r) => r.sold >= this.data.min_priced);
    }
    /** Only models whose value loss is known well enough to judge. */
    get safetyRows() {
        return this.speedRows.filter((r) => r.band);
    }
    get speedChart() {
        const average = this.data.kpis.days;
        const good = (r) => r.band === "high" && r.days <= average;
        const bad = (r) => r.band === "low" && r.days > average;
        const series = (label, test, color, named) => ({
            label,
            named,
            data: this.safetyRows
                .filter(test)
                .map((r) => ({ x: r.kept, y: r.days, name: r.name, sold: r.sold })),
            backgroundColor: color,
            borderColor: COLORS.surface,
            borderWidth: 2,
            radius: 7,
            hoverRadius: 9,
            hitRadius: 12,
        });
        return {
            type: "scatter",
            data: {
                datasets: [
                    series(_t("Safe: holds value, sells fast"), good, COLORS.blue, true),
                    series(_t("Risk: loses value, sells slowly"), bad, COLORS.orange, true),
                    series(_t("Other models"), (r) => !good(r) && !bad(r), COLORS.gray, false),
                ],
            },
            options: {
                maintainAspectRatio: false,
                animation: ENTER,
                scales: {
                    x: this.axis(_t("Value kept after 5 years (market)"), {
                        ticks: { callback: (v) => `${v}%` },
                        // room on both sides for the names
                        scale: {
                            suggestedMin: Math.min(...this.safetyRows.map((r) => r.kept)) - 8,
                            suggestedMax: Math.max(...this.safetyRows.map((r) => r.kept)) + 5,
                        },
                    }),
                    y: this.axis(_t("Our days to sell"), { scale: { grace: "10%" } }),
                },
                plugins: {
                    legend: {
                        position: "top",
                        align: "start",
                        labels: { color: COLORS.muted, font: FONT, usePointStyle: true, boxHeight: 7 },
                    },
                    tooltip: this.tooltip({
                        title: (items) => items[0]?.raw.name,
                        label: ({ raw }) => [
                            _t("%s days to sell", raw.y.toFixed(0)),
                            _t("%s of value kept", `${raw.x.toFixed(1)}%`),
                            _t("%s cars sold", raw.sold),
                        ],
                    }),
                },
            },
            plugins: [scatterNotes(average)],
        };
    }

    get lossRows() {
        return [...this.speedRows].sort((a, b) => b.loss - a.loss).slice(0, 8);
    }
    get lossChart() {
        const rows = this.lossRows;
        const bar = (label, key, color) => ({
            label,
            data: rows.map((r) => r[key]),
            backgroundColor: color,
            borderColor: COLORS.surface,
            borderWidth: { top: 1, bottom: 1 },
            borderRadius: 4,
            maxBarThickness: 14,
        });
        return {
            type: "bar",
            data: {
                labels: rows.map((r) => r.name),
                datasets: [
                    bar(_t("Our margin"), "margin", COLORS.blue),
                    bar(_t("Value lost while waiting (estimate)"), "loss", COLORS.orange),
                ],
            },
            options: {
                indexAxis: "y",
                maintainAspectRatio: false,
                animation: ENTER,
                interaction: { mode: "index", axis: "y", intersect: false },
                scales: {
                    x: this.axis(_t("% of the car's price"), {
                        ticks: { callback: (v) => `${v}%` },
                        scale: { beginAtZero: true },
                    }),
                    y: this.axis("", { grid: false, ticks: { color: COLORS.ink, autoSkip: false } }),
                },
                plugins: {
                    legend: {
                        position: "top",
                        align: "start",
                        labels: { color: COLORS.muted, font: FONT, boxWidth: 12, boxHeight: 12 },
                    },
                    tooltip: this.tooltip({
                        label: (item) => `${item.raw.toFixed(1)}%  ${item.dataset.label}`,
                        footer: (items) => _t("%s days to sell", rows[items[0].dataIndex].days.toFixed(0)),
                    }),
                },
            },
        };
    }

    // --- navigation ---------------------------------------------------
    openCar(car) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "sevens.vehicle",
            res_id: car.id,
            views: [[false, "form"]],
        });
    }
    openModel(row) {
        const domain = [["model_id", "=", row.id]];
        if (this.state.branch) {
            domain.push(["branch_id", "=", parseInt(this.state.branch)]);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: row.name,
            res_model: "sevens.vehicle",
            domain,
            views: [[false, "list"], [false, "form"]],
        });
    }
}

registry.category("actions").add("sevens_auto.market_dashboard", MarketDashboard);
