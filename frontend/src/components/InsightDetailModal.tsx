import React, { useState } from 'react';
import { Insight } from '../pages/IntelligencePages';

interface Props {
  insight: Insight;
  onClose: () => void;
}

const InsightDetailModal: React.FC<Props> = ({ insight, onClose }) => {
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <header className="modal-header">
          <h3>{insight.title}</h3>
          <button className="close" onClick={onClose}>✕</button>
        </header>
        <section className="modal-body">
          <p><strong>Category:</strong> {insight.category}</p>
          <p><strong>Scope:</strong> {insight.scope_type} – {insight.scope}</p>
          <p><strong>Importance:</strong> {insight.importance}</p>
          <p><strong>Explanation:</strong> {insight.explanation}</p>
          {insight.confidence !== undefined && (
            <p><strong>Confidence:</strong> {(insight.confidence * 100).toFixed(0)}%</p>
          )}
          {insight.limitations && insight.limitations.length > 0 && (
            <div>
              <strong>Limitations:</strong>
              <ul>
                {insight.limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
          <h4>Sources</h4>
          <ul>
            {insight.sources.map((src, i) => (
              <li key={i}>{JSON.stringify(src)}</li>
            ))}
          </ul>
          <h4>Metrics</h4>
          <pre>{JSON.stringify(insight.metrics, null, 2)}</pre>
        </section>
      </div>
    </div>
  );
};

export default InsightDetailModal;
