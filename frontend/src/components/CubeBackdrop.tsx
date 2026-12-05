import { useEffect, useRef, useState } from "react";

// Inspired by Can Tastemel's original effect for the Lambda landing page.
const radius = 3;
const maxAngle = 45;
const faces = ["front", "back", "left", "right", "top", "bottom"];

export function CubeBackdrop() {
  const gridRef = useRef<HTMLDivElement>(null);
  const [{ columns, rows }, setGridSize] = useState({ columns: 0, rows: 0 });

  useEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      const pitch = Math.max(68, width / 40, height / 24);
      const columns = Math.ceil(width / pitch);
      const rows = Math.ceil(height / pitch);
      setGridSize((previous) => previous.columns === columns && previous.rows === rows ? previous : { columns, rows });
    });
    observer.observe(grid);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const grid = gridRef.current;
    if (!grid || !columns || !rows) return;
    const tiles = Array.from(grid.querySelectorAll<HTMLElement>(".cube-tile"));
    const cubes = Array.from(grid.querySelectorAll<HTMLElement>(".cube-solid"));
    const cells = tiles.map((_, index) => ({ index, column: index % columns, row: Math.floor(index / columns) }));
    const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;

    function offset(event: PointerEvent | MouseEvent, bounds: DOMRect, column: number, row: number) {
      return {
        x: (event.clientX - bounds.left) / (bounds.width / columns) - column - 0.5,
        y: (event.clientY - bounds.top) / (bounds.height / rows) - row - 0.5,
      };
    }

    function reset() {
      cancelAnimationFrame(frame);
      cubes.forEach((cube) => cube.style.removeProperty("transform"));
      tiles.forEach((tile) => tile.getAnimations().forEach((animation) => animation.cancel()));
    }

    function track(event: PointerEvent) {
      if (!grid || reducedMotion.matches || event.pointerType === "touch") return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const bounds = grid.getBoundingClientRect();
        for (const { index, column, row } of cells) {
          const { x, y } = offset(event, bounds, column, row);
          const distance = Math.hypot(x, y);
          const tilt = Math.max(0, 1 - distance / radius) * maxAngle / (1 + distance);
          cubes[index].style.transform = tilt ? `rotateX(${-y * tilt * 2}deg) rotateY(${x * tilt * 2}deg)` : "";
        }
      });
    }

    function ripple(event: MouseEvent) {
      if (!grid || !event.detail || reducedMotion.matches) return;
      const bounds = grid.getBoundingClientRect();
      if (event.clientX < bounds.left || event.clientX > bounds.right ||
          event.clientY < bounds.top || event.clientY > bounds.bottom) return;
      for (const { index, column, row } of cells) {
        const { x, y } = offset(event, bounds, column, row);
        const tile = tiles[index];
        tile.getAnimations().forEach((animation) => animation.cancel());
        tile.animate([
          { transform: "scale(1)" },
          { transform: "scale(0.84) rotate(-9deg)", offset: 0.34 },
          { transform: "scale(1)" },
        ], { delay: Math.hypot(x, y) * 55, duration: 510, easing: "ease-in-out" });
      }
    }

    window.addEventListener("pointermove", track, { passive: true });
    document.documentElement.addEventListener("pointerleave", reset);
    window.addEventListener("click", ripple, true);
    reducedMotion.addEventListener("change", reset);
    return () => {
      reset();
      window.removeEventListener("pointermove", track);
      document.documentElement.removeEventListener("pointerleave", reset);
      window.removeEventListener("click", ripple, true);
      reducedMotion.removeEventListener("change", reset);
    };
  }, [columns, rows]);

  return (
    <div className="cube-backdrop" ref={gridRef} aria-hidden="true" style={{
      gridTemplateColumns: columns ? `repeat(${columns}, minmax(0, 1fr))` : undefined,
      gridTemplateRows: rows ? `repeat(${rows}, minmax(0, 1fr))` : undefined,
    }}>
      {Array.from({ length: columns * rows }, (_, index) => (
        <div className="cube-tile" key={index}>
          <div className="cube-solid">
            {faces.map((face) => <span className={`cube-face cube-face--${face}`} key={face} />)}
          </div>
        </div>
      ))}
    </div>
  );
}
