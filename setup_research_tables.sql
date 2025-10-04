CREATE TABLE IF NOT EXISTS directives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    description TEXT NOT NULL,
    directive_type VARCHAR(100) DEFAULT 'general_research',
    status VARCHAR(50) DEFAULT 'pending',
    priority INTEGER DEFAULT 0,
    assigned_to VARCHAR(100),
    assigned_node VARCHAR(100),
    result_artifact_id VARCHAR(100),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    metadata JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS escalations (
    id UUID PRIMARY KEY,
    directive_id UUID REFERENCES directives(id),
    node_id VARCHAR(100),
    reason VARCHAR(100),
    details TEXT,
    status VARCHAR(50) DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_directives_status ON directives(status);
CREATE INDEX IF NOT EXISTS idx_directives_assigned ON directives(assigned_to);
CREATE INDEX IF NOT EXISTS idx_escalations_directive ON escalations(directive_id);