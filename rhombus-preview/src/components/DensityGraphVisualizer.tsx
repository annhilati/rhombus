import React, { useState, useMemo, useEffect } from 'react';
import { Identifier, WorldgenRegistries } from 'deepslate';
import { densityReferences, sampleCurve, sampleDistribution } from '../lib/densityGraph';
import { getNiceTicks, formatTick } from '../lib/graphAxis';
import { loadDeepslateRuntime } from '../lib/deepslate';
import type { RhombusContextFile } from '../types';

export interface DensityGraphVisualizerProps {
  onClose: () => void;
  file: RhombusContextFile;
  contextFiles: RhombusContextFile[];
}

export default function DensityGraphVisualizer({ onClose, file, contextFiles }: DensityGraphVisualizerProps) {
  const [mode, setMode] = useState<'curve' | 'distribution'>('distribution');
  const [selectedRef, setSelectedRef] = useState<string>('');
  const [xMinInput, setXMinInput] = useState<string>('-5');
  const [xMaxInput, setXMaxInput] = useState<string>('5');

  const xMin = parseFloat(xMinInput);
  const xMax = parseFloat(xMaxInput);

  // Close modal on Escape key press
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [onClose]);

  const { density, availableRefs, parseError } = useMemo(() => {
    try {
      const runtime = loadDeepslateRuntime();
      runtime.registerFiles(contextFiles);
      const errors = runtime.errorsFor(file);
      const density = WorldgenRegistries.DENSITY_FUNCTION.getOrThrow(Identifier.parse(file.id));
      return {
        density, availableRefs: densityReferences(density),
        parseError: errors.map(e => `${e.fileId}: ${e.error}`).join('\n')
      };
    } catch (error) {
      return { parseError: String(error), availableRefs: [] as string[] };
    }
  }, [file, contextFiles]);

  const reference = availableRefs.includes(selectedRef) ? selectedRef : availableRefs[0];
  const { graphData, errorMsg } = useMemo(() => {
    try {
      if (!density || (mode === 'distribution' && parseError)) return { errorMsg: parseError };
      if (mode === 'distribution') return { graphData: sampleDistribution(density) };
      if (!reference) return {};
      return { graphData: sampleCurve(density, reference, xMin, xMax) };
    } catch (error) {
      return { errorMsg: error instanceof Error ? error.message : String(error) };
    }
  }, [density, parseError, reference, xMin, xMax, mode]);

  const svgContent = useMemo(() => {
    if (!graphData) return null;
    const width = 800, height = 400, padX = 60, padTop = 30, padBottom = 40;

    if (graphData.type === 'curve') {
        const { points, actualMinY, actualMaxY, safeMinX, safeMaxX } = graphData;

        let minX = safeMinX, maxX = safeMaxX;
        let minY = actualMinY, maxY = actualMaxY;
        
        const xTicksObj = getNiceTicks(minX, maxX, 8);
        minX = xTicksObj.niceMin;
        maxX = xTicksObj.niceMax;
        
        const yTicksObj = getNiceTicks(minY, maxY, 6);
        minY = yTicksObj.niceMin;
        maxY = yTicksObj.niceMax;

        const mapX = (x: number) => padX + ((x - minX) / (maxX - minX)) * (width - padX * 2);
        const mapY = (y: number) => height - padBottom - ((y - minY) / (maxY - minY)) * (height - padTop - padBottom);

        const zeroY = minY <= 0 && maxY >= 0 ? mapY(0) : height - padBottom;
        const zeroX = minX <= 0 && maxX >= 0 ? mapX(0) : padX;

        const xAxisTicks = xTicksObj.ticks.map((t: number) => (
          <text key={`xt_${t}`} x={mapX(t)} y={height - padBottom + 20} fill="#aaa" fontSize="12" fontFamily="sans-serif" textAnchor="middle">{formatTick(t)}</text>
        ));

        const yAxisTicks = yTicksObj.ticks.map((t: number) => (
          <text key={`yt_${t}`} x={padX - 10} y={mapY(t)} fill="#aaa" fontSize="12" fontFamily="sans-serif" textAnchor="end" dominantBaseline="middle">{formatTick(t)}</text>
        ));

        const gridLines = yTicksObj.ticks.map((t: number) => (
          <line key={`gl_${t}`} x1={padX} y1={mapY(t)} x2={width - padX} y2={mapY(t)} stroke="#333" strokeWidth="1" strokeDasharray="4 4" />
        ));

        let pathD = `M ${mapX(points[0].x)} ${mapY(points[0].y)}`;
        for (let i = 1; i < points.length; i++) {
          pathD += ` L ${mapX(points[i].x)} ${mapY(points[i].y)}`;
        }

        return (
          <svg width="100%" height="100%" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid meet" style={{ background: '#1e1e1e', borderRadius: '8px', border: '1px solid #333' }}>
            {gridLines}
            <line x1={padX} y1={zeroY} x2={width - padX} y2={zeroY} stroke="#555" strokeWidth="1.5" />
            <line x1={zeroX} y1={padTop} x2={zeroX} y2={height - padBottom} stroke="#555" strokeWidth="1.5" />
            <path d={pathD} fill="none" stroke="#35aaf3" strokeWidth="2.5" />
            {xAxisTicks}
            {yAxisTicks}
          </svg>
        );
    } else {
        const { histogram, minV, maxV, maxCount, bins } = graphData;
        const binWidth = (width - padX * 2) / bins;
        
        const xTicksObj = getNiceTicks(minV, maxV, 8);
        const mapX = (v: number) => padX + ((v - minV) / (maxV - minV)) * (width - padX * 2);
        
        const xAxisTicks = xTicksObj.ticks.filter(t => t >= minV && t <= maxV).map((t: number) => (
          <text key={`xt_${t}`} x={mapX(t)} y={height - padBottom + 20} fill="#aaa" fontSize="12" fontFamily="sans-serif" textAnchor="middle">{formatTick(t)}</text>
        ));
        
        const bars = histogram.map((count: number, i: number) => {
            const barH = (count / maxCount) * (height - padTop - padBottom);
            const x = padX + i * binWidth;
            const y = height - padBottom - barH;
            return <rect key={`bar_${i}`} x={x} y={y} width={Math.max(1, binWidth - 1)} height={barH} fill="#35aaf3" opacity="0.8" />;
        });

        return (
          <svg width="100%" height="100%" viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="xMidYMid meet" style={{ background: '#1e1e1e', borderRadius: '8px', border: '1px solid #333' }}>
            {bars}
            <line x1={padX} y1={height - padBottom} x2={width - padX} y2={height - padBottom} stroke="#555" strokeWidth="1.5" />
            {xAxisTicks}
          </svg>
        );
    }
  }, [graphData]);

  return (
    <div className="density-graph-modal">
      <div className="density-graph-modal-content">
        <div className="density-graph-header">
          <h2>Density Function Graph · {file.id}</h2>
          <button className="close-button" onClick={onClose}>×</button>
        </div>
        <div className="density-graph-controls" style={{ display: 'flex', gap: '15px', alignItems: 'center' }}>
          <div className="control-group">
            <label>Mode:</label>
            <select value={mode} onChange={e => setMode(e.target.value as any)}>
              <option value="distribution">Value Distribution</option>
              <option value="curve">Transformation Curve</option>
            </select>
          </div>
          {mode === 'curve' && (
              <>
                  <div className="control-group">
                    <label>Reference:</label>
                    <select value={reference ?? ''} onChange={e => setSelectedRef(e.target.value)}>
                      {availableRefs.length === 0 && <option value="">No references found</option>}
                      {availableRefs.map(r => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </div>
                  <div className="control-group">
                    <label>X-Min:</label>
                    <input type="number" value={xMinInput} onChange={e => setXMinInput(e.target.value)} />
                  </div>
                  <div className="control-group">
                    <label>X-Max:</label>
                    <input type="number" value={xMaxInput} onChange={e => setXMaxInput(e.target.value)} />
                  </div>
              </>
          )}
        </div>
        <div className="density-graph-canvas">
          {svgContent || (
            <div className="no-data">
                {errorMsg ? (
                    <div className="selectable" style={{color: '#ff6b6b', whiteSpace: 'pre-wrap', textAlign: 'left', background: '#333', padding: '10px', borderRadius: '4px'}}>
                        <strong>Error:</strong><br/>{errorMsg}
                    </div>
                ) : (
                    "Cannot generate graph. Select a valid reference or check min/max values."
                )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
