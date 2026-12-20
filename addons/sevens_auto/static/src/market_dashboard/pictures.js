import { Component, onMounted, onPatched, onWillUnmount, signal, t, useProps } from "@odoo/owl";

/** True when the user asked their system for less movement. */
export const CALM = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** A number that counts from its last value to the new one. */
export class CountUp extends Component {
    static template = "sevens_auto.CountUp";
    props = useProps({
        value: t.any(),
        digits: t.number().optional(0),
        plus: t.boolean().optional(false),
        suffix: t.string().optional(""),
    });
    ref = signal.ref();

    setup() {
        this.shown = 0;
        onMounted(() => this.run());
        onPatched(() => this.run());
        onWillUnmount(() => this.stop());
    }

    write(value) {
        const { digits, plus, suffix } = this.props;
        const text = value.toLocaleString("en-US", {
            minimumFractionDigits: digits,
            maximumFractionDigits: digits,
        });
        this.ref().textContent = `${plus && value > 0 ? "+" : ""}${text}${suffix}`;
        this.shown = value;
    }

    stop() {
        cancelAnimationFrame(this.frame);
        clearTimeout(this.timer);
    }

    run() {
        this.stop();
        const to = this.props.value;
        if (typeof to !== "number") {
            this.ref().textContent = "–";
            this.shown = 0;
            return;
        }
        // browsers stop animation frames in a hidden tab: show the value at once
        if (CALM || document.hidden) {
            this.write(to);
            return;
        }
        const from = this.shown;
        const start = performance.now();
        const step = (now) => {
            const part = Math.min(1, Math.max(0, (now - start) / 900));
            this.write(part === 1 ? to : from + (to - from) * (1 - (1 - part) ** 3));
            if (part < 1) {
                this.frame = requestAnimationFrame(step);
            }
        };
        this.frame = requestAnimationFrame(step);
        this.timer = setTimeout(() => {
            this.stop();
            this.write(to);
        }, 1500);
    }
}

/** Side view of a car, drawn for this module. Takes the text colour. */
export class CarPicture extends Component {
    static template = "sevens_auto.CarPicture";
    props = useProps({ segment: t.any().optional("sedan") });

    get shape() {
        const { segment } = this.props;
        return segment === "pickup" ? "pickup" : ["suv", "van"].includes(segment) ? "suv" : "sedan";
    }
}

/** The small scene on top of each advice card. */
export class InsightPicture extends Component {
    static template = "sevens_auto.InsightPicture";
    props = useProps({ kind: t.string() });
}
