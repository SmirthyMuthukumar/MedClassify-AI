-- MedClassify AI - PostgreSQL schema (generated from app/db.py; the API also creates it on startup)

CREATE TABLE assessments (
	id VARCHAR(12) NOT NULL, 
	parent_id VARCHAR(12), 
	revision INTEGER NOT NULL, 
	device_name VARCHAR(300) NOT NULL, 
	decision_status VARCHAR(40) NOT NULL, 
	proposed_class VARCHAR(2), 
	confidence FLOAT NOT NULL, 
	review_status VARCHAR(40) NOT NULL, 
	final_class VARCHAR(2), 
	engine_version VARCHAR(20) NOT NULL, 
	policy VARCHAR(20) NOT NULL, 
	request JSONB NOT NULL, 
	report JSONB NOT NULL, 
	created_by VARCHAR(120), 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(parent_id) REFERENCES assessments (id)
);

CREATE INDEX ix_assessments_created_at ON assessments (created_at);

CREATE INDEX ix_assessments_device_name ON assessments (device_name);

CREATE INDEX ix_assessments_parent_id ON assessments (parent_id);

CREATE INDEX ix_assessments_review_status ON assessments (review_status);

CREATE INDEX ix_assessments_status_created ON assessments (review_status, created_at);

CREATE INDEX ix_assessments_decision_status ON assessments (decision_status);

CREATE TABLE audit_events (
	id SERIAL NOT NULL, 
	assessment_id VARCHAR(12), 
	event VARCHAR(40) NOT NULL, 
	actor VARCHAR(120), 
	detail JSONB, 
	at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(assessment_id) REFERENCES assessments (id) ON DELETE CASCADE
);

CREATE INDEX ix_audit_events_assessment_id ON audit_events (assessment_id);

CREATE TABLE reviews (
	id SERIAL NOT NULL, 
	assessment_id VARCHAR(12) NOT NULL, 
	reviewer VARCHAR(120) NOT NULL, 
	reviewer_role VARCHAR(120), 
	decision VARCHAR(20) NOT NULL, 
	final_class VARCHAR(2), 
	comments TEXT, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(assessment_id) REFERENCES assessments (id) ON DELETE CASCADE
);

CREATE INDEX ix_reviews_assessment_id ON reviews (assessment_id);
