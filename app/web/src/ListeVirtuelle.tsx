import { useVirtualizer } from "@tanstack/react-virtual";
import { useEffect, useRef, type ReactNode } from "react";

type Props<T> = {
  elements: T[];
  hauteur: number;
  cle: (element: T) => string | number;
  actif: number;
  rendu: (element: T) => ReactNode;
};

export default function ListeVirtuelle<T>({ elements, hauteur, cle, actif, rendu }: Props<T>) {
  const parent = useRef<HTMLDivElement>(null);
  const virtuel = useVirtualizer({
    count: elements.length,
    getScrollElement: () => parent.current,
    estimateSize: () => hauteur,
    overscan: 10,
  });

  useEffect(() => {
    if (actif >= 0) virtuel.scrollToIndex(actif, { align: "auto" });
  }, [actif, virtuel]);

  return (
    <div ref={parent} className="liste-virtuelle">
      <div style={{ height: virtuel.getTotalSize(), position: "relative" }}>
        {virtuel.getVirtualItems().map((item) => (
          <div
            key={cle(elements[item.index])}
            className="ligne-virtuelle"
            style={{ height: item.size, transform: `translateY(${item.start}px)` }}
          >
            {rendu(elements[item.index])}
          </div>
        ))}
      </div>
    </div>
  );
}
