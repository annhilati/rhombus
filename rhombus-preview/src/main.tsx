import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App'
import './styles.scss'
import { densityFunctions } from './lib/densityFunctions'
import * as deepslate from 'deepslate'
import * as pako from 'pako'
import DensityVisualizer from './components/DensityVisualizer'
import TerrainVisualizer from './components/TerrainVisualizer'

window.rhombus = {
  React,
  deepslate,
  pako,
  densityFunctions,
  visualizers: new Map([
    ['worldgen/density_function', DensityVisualizer],
    ['worldgen/noise', DensityVisualizer],
    ['worldgen/noise_settings', TerrainVisualizer]
  ]),
}

ReactDOM.createRoot(document.getElementById('root') as HTMLElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
)
