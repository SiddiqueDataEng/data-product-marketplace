#!/usr/bin/env python3
"""
Data Product Marketplace Platform - Internal data marketplace for self-service analytics
"""

from flask import Flask, request, jsonify, render_template_string
from flask_sqlalchemy import SQLAlchemy
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import logging
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, asdict
import json
import uuid
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3

# Initialize Flask app
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///marketplace.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['JWT_SECRET_KEY'] = 'your-secret-key'  # Change in production

db = SQLAlchemy(app)
jwt = JWTManager(app)

# Database Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    team = db.Column(db.String(50))
    role = db.Column(db.String(20), default='consumer')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class DataProduct(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50))
    owner_team = db.Column(db.String(50))
    data_source = db.Column(db.String(200))
    schema_definition = db.Column(db.Text)
    quality_score = db.Column(db.Float, default=0.0)
    usage_count = db.Column(db.Integer, default=0)
    rating = db.Column(db.Float, default=0.0)
    price_per_query = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)

class AccessRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.String(50), nullable=False)
    business_justification = db.Column(db.Text)
    status = db.Column(db.String(20), default='pending')
    requested_at = db.Column(db.DateTime, default=datetime.utcnow)
    approved_at = db.Column(db.DateTime)
    approved_by = db.Column(db.String(80))

class UsageLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.String(50), nullable=False)
    query_type = db.Column(db.String(50))
    rows_returned = db.Column(db.Integer)
    execution_time_ms = db.Column(db.Integer)
    cost = db.Column(db.Float)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class ProductRating(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.String(50), nullable=False)
    rating = db.Column(db.Integer)  # 1-5 stars
    review = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@dataclass
class QualityMetrics:
    completeness: float
    accuracy: float
    consistency: float
    timeliness: float
    overall_score: float

class DataProductMarketplace:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def calculate_quality_score(self, product_id: str) -> QualityMetrics:
        """Calculate comprehensive quality score for a data product"""
        # Simulate quality assessment (in real implementation, this would connect to actual data)
        completeness = np.random.uniform(0.85, 1.0)
        accuracy = np.random.uniform(0.80, 0.98)
        consistency = np.random.uniform(0.75, 0.95)
        timeliness = np.random.uniform(0.70, 1.0)
        
        # Weighted overall score
        overall_score = (
            completeness * 0.25 +
            accuracy * 0.30 +
            consistency * 0.25 +
            timeliness * 0.20
        )
        
        return QualityMetrics(
            completeness=completeness,
            accuracy=accuracy,
            consistency=consistency,
            timeliness=timeliness,
            overall_score=overall_score
        )
    
    def update_product_quality(self, product_id: str):
        """Update quality score for a data product"""
        product = DataProduct.query.filter_by(product_id=product_id).first()
        if product:
            metrics = self.calculate_quality_score(product_id)
            product.quality_score = metrics.overall_score
            product.updated_at = datetime.utcnow()
            db.session.commit()
            self.logger.info(f"Updated quality score for {product_id}: {metrics.overall_score:.2f}")
    
    def calculate_usage_cost(self, product_id: str, rows_returned: int, execution_time_ms: int) -> float:
        """Calculate cost for data product usage"""
        product = DataProduct.query.filter_by(product_id=product_id).first()
        if not product:
            return 0.0
        
        base_cost = product.price_per_query
        
        # Additional costs based on usage
        row_cost = rows_returned * 0.001  # $0.001 per row
        time_cost = execution_time_ms * 0.00001  # $0.00001 per ms
        
        total_cost = base_cost + row_cost + time_cost
        return round(total_cost, 4)
    
    def log_usage(self, user_id: int, product_id: str, query_type: str, 
                  rows_returned: int, execution_time_ms: int):
        """Log data product usage"""
        cost = self.calculate_usage_cost(product_id, rows_returned, execution_time_ms)
        
        usage_log = UsageLog(
            user_id=user_id,
            product_id=product_id,
            query_type=query_type,
            rows_returned=rows_returned,
            execution_time_ms=execution_time_ms,
            cost=cost
        )
        
        db.session.add(usage_log)
        
        # Update product usage count
        product = DataProduct.query.filter_by(product_id=product_id).first()
        if product:
            product.usage_count += 1
            
        db.session.commit()
        self.logger.info(f"Logged usage for {product_id} by user {user_id}, cost: ${cost}")
    
    def get_usage_analytics(self, product_id: str, days: int = 30) -> Dict[str, Any]:
        """Get usage analytics for a data product"""
        start_date = datetime.utcnow() - timedelta(days=days)
        
        usage_logs = UsageLog.query.filter(
            UsageLog.product_id == product_id,
            UsageLog.timestamp >= start_date
        ).all()
        
        if not usage_logs:
            return {
                'total_queries': 0,
                'total_cost': 0.0,
                'avg_execution_time': 0,
                'total_rows_returned': 0,
                'unique_users': 0,
                'daily_usage': []
            }
        
        total_queries = len(usage_logs)
        total_cost = sum(log.cost for log in usage_logs)
        avg_execution_time = sum(log.execution_time_ms for log in usage_logs) / total_queries
        total_rows_returned = sum(log.rows_returned for log in usage_logs)
        unique_users = len(set(log.user_id for log in usage_logs))
        
        # Daily usage breakdown
        daily_usage = {}
        for log in usage_logs:
            date_key = log.timestamp.date().isoformat()
            if date_key not in daily_usage:
                daily_usage[date_key] = {'queries': 0, 'cost': 0.0}
            daily_usage[date_key]['queries'] += 1
            daily_usage[date_key]['cost'] += log.cost
        
        return {
            'total_queries': total_queries,
            'total_cost': round(total_cost, 2),
            'avg_execution_time': round(avg_execution_time, 2),
            'total_rows_returned': total_rows_returned,
            'unique_users': unique_users,
            'daily_usage': [
                {'date': date, 'queries': data['queries'], 'cost': data['cost']}
                for date, data in sorted(daily_usage.items())
            ]
        }

# Initialize marketplace
marketplace = DataProductMarketplace()

# API Routes
@app.route('/api/register', methods=['POST'])
def register():
    """Register new user"""
    data = request.get_json()
    
    if User.query.filter_by(username=data['username']).first():
        return jsonify({'error': 'Username already exists'}), 400
    
    user = User(
        username=data['username'],
        email=data['email'],
        password_hash=generate_password_hash(data['password']),
        team=data.get('team', ''),
        role=data.get('role', 'consumer')
    )
    
    db.session.add(user)
    db.session.commit()
    
    return jsonify({'message': 'User registered successfully'}), 201

@app.route('/api/login', methods=['POST'])
def login():
    """User login"""
    data = request.get_json()
    user = User.query.filter_by(username=data['username']).first()
    
    if user and check_password_hash(user.password_hash, data['password']):
        access_token = create_access_token(identity=user.username)
        return jsonify({'access_token': access_token}), 200
    
    return jsonify({'error': 'Invalid credentials'}), 401

@app.route('/api/products', methods=['GET'])
@jwt_required()
def get_products():
    """Get all available data products"""
    category = request.args.get('category')
    search = request.args.get('search')
    
    query = DataProduct.query.filter_by(is_active=True)
    
    if category:
        query = query.filter_by(category=category)
    
    if search:
        query = query.filter(DataProduct.name.contains(search))
    
    products = query.all()
    
    result = []
    for product in products:
        result.append({
            'product_id': product.product_id,
            'name': product.name,
            'description': product.description,
            'category': product.category,
            'owner_team': product.owner_team,
            'quality_score': product.quality_score,
            'usage_count': product.usage_count,
            'rating': product.rating,
            'price_per_query': product.price_per_query,
            'created_at': product.created_at.isoformat()
        })
    
    return jsonify(result)

@app.route('/api/products', methods=['POST'])
@jwt_required()
def create_product():
    """Create new data product"""
    data = request.get_json()
    current_user = get_jwt_identity()
    
    product = DataProduct(
        product_id=str(uuid.uuid4()),
        name=data['name'],
        description=data['description'],
        category=data['category'],
        owner_team=data['owner_team'],
        data_source=data['data_source'],
        schema_definition=json.dumps(data.get('schema', {})),
        price_per_query=data.get('price_per_query', 0.0)
    )
    
    db.session.add(product)
    db.session.commit()
    
    # Calculate initial quality score
    marketplace.update_product_quality(product.product_id)
    
    return jsonify({'product_id': product.product_id, 'message': 'Product created successfully'}), 201

@app.route('/api/products/<product_id>/request-access', methods=['POST'])
@jwt_required()
def request_access(product_id):
    """Request access to a data product"""
    data = request.get_json()
    current_user = get_jwt_identity()
    
    user = User.query.filter_by(username=current_user).first()
    
    access_request = AccessRequest(
        request_id=str(uuid.uuid4()),
        user_id=user.id,
        product_id=product_id,
        business_justification=data.get('justification', '')
    )
    
    db.session.add(access_request)
    db.session.commit()
    
    return jsonify({'request_id': access_request.request_id, 'message': 'Access request submitted'}), 201

@app.route('/api/products/<product_id>/query', methods=['POST'])
@jwt_required()
def query_product(product_id):
    """Query a data product (simulate data access)"""
    current_user = get_jwt_identity()
    user = User.query.filter_by(username=current_user).first()
    
    # Check if user has access (simplified - in real implementation, check access permissions)
    data = request.get_json()
    query_type = data.get('query_type', 'select')
    
    # Simulate query execution
    rows_returned = np.random.randint(10, 10000)
    execution_time_ms = np.random.randint(100, 5000)
    
    # Log usage
    marketplace.log_usage(user.id, product_id, query_type, rows_returned, execution_time_ms)
    
    # Return simulated results
    return jsonify({
        'rows_returned': rows_returned,
        'execution_time_ms': execution_time_ms,
        'cost': marketplace.calculate_usage_cost(product_id, rows_returned, execution_time_ms),
        'data': f"Simulated data for {product_id}"
    })

@app.route('/api/products/<product_id>/analytics', methods=['GET'])
@jwt_required()
def get_product_analytics(product_id):
    """Get analytics for a data product"""
    days = int(request.args.get('days', 30))
    analytics = marketplace.get_usage_analytics(product_id, days)
    return jsonify(analytics)

@app.route('/api/products/<product_id>/rate', methods=['POST'])
@jwt_required()
def rate_product(product_id):
    """Rate a data product"""
    data = request.get_json()
    current_user = get_jwt_identity()
    user = User.query.filter_by(username=current_user).first()
    
    # Check if user already rated this product
    existing_rating = ProductRating.query.filter_by(
        user_id=user.id,
        product_id=product_id
    ).first()
    
    if existing_rating:
        existing_rating.rating = data['rating']
        existing_rating.review = data.get('review', '')
    else:
        rating = ProductRating(
            user_id=user.id,
            product_id=product_id,
            rating=data['rating'],
            review=data.get('review', '')
        )
        db.session.add(rating)
    
    db.session.commit()
    
    # Update product average rating
    ratings = ProductRating.query.filter_by(product_id=product_id).all()
    avg_rating = sum(r.rating for r in ratings) / len(ratings)
    
    product = DataProduct.query.filter_by(product_id=product_id).first()
    product.rating = avg_rating
    db.session.commit()
    
    return jsonify({'message': 'Rating submitted successfully'})

@app.route('/api/my-usage', methods=['GET'])
@jwt_required()
def get_my_usage():
    """Get current user's usage statistics"""
    current_user = get_jwt_identity()
    user = User.query.filter_by(username=current_user).first()
    
    days = int(request.args.get('days', 30))
    start_date = datetime.utcnow() - timedelta(days=days)
    
    usage_logs = UsageLog.query.filter(
        UsageLog.user_id == user.id,
        UsageLog.timestamp >= start_date
    ).all()
    
    total_cost = sum(log.cost for log in usage_logs)
    total_queries = len(usage_logs)
    
    # Group by product
    product_usage = {}
    for log in usage_logs:
        if log.product_id not in product_usage:
            product_usage[log.product_id] = {'queries': 0, 'cost': 0.0}
        product_usage[log.product_id]['queries'] += 1
        product_usage[log.product_id]['cost'] += log.cost
    
    return jsonify({
        'total_cost': round(total_cost, 2),
        'total_queries': total_queries,
        'product_usage': product_usage
    })

# Web Interface
@app.route('/')
def index():
    """Main marketplace interface"""
    return render_template_string("""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Data Product Marketplace</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 40px; }
            .product { border: 1px solid #ddd; padding: 20px; margin: 10px 0; border-radius: 5px; }
            .quality-score { color: green; font-weight: bold; }
            .price { color: blue; }
            button { background: #007cba; color: white; padding: 10px 20px; border: none; border-radius: 3px; cursor: pointer; }
            button:hover { background: #005a87; }
        </style>
    </head>
    <body>
        <h1>🛒 Data Product Marketplace</h1>
        <p>Discover, access, and consume data products across your organization</p>
        
        <div id="products">
            <h2>Available Data Products</h2>
            <div id="product-list">Loading products...</div>
        </div>
        
        <script>
            // Simple JavaScript to load products (in real implementation, use proper authentication)
            fetch('/api/products')
                .then(response => response.json())
                .then(products => {
                    const productList = document.getElementById('product-list');
                    productList.innerHTML = products.map(product => `
                        <div class="product">
                            <h3>${product.name}</h3>
                            <p>${product.description}</p>
                            <p><strong>Category:</strong> ${product.category}</p>
                            <p><strong>Owner:</strong> ${product.owner_team}</p>
                            <p><strong>Quality Score:</strong> <span class="quality-score">${(product.quality_score * 100).toFixed(1)}%</span></p>
                            <p><strong>Usage Count:</strong> ${product.usage_count}</p>
                            <p><strong>Price:</strong> <span class="price">$${product.price_per_query} per query</span></p>
                            <button onclick="requestAccess('${product.product_id}')">Request Access</button>
                        </div>
                    `).join('');
                })
                .catch(error => {
                    document.getElementById('product-list').innerHTML = 'Error loading products. Please ensure you are authenticated.';
                });
            
            function requestAccess(productId) {
                alert('Access request functionality requires authentication. Use the API endpoints.');
            }
        </script>
    </body>
    </html>
    """)

def init_sample_data():
    """Initialize sample data"""
    # Create sample users
    if not User.query.first():
        users = [
            User(username='admin', email='admin@company.com', 
                 password_hash=generate_password_hash('admin123'), 
                 team='Data Engineering', role='admin'),
            User(username='analyst1', email='analyst1@company.com', 
                 password_hash=generate_password_hash('password'), 
                 team='Marketing', role='consumer'),
            User(username='scientist1', email='scientist1@company.com', 
                 password_hash=generate_password_hash('password'), 
                 team='Data Science', role='producer')
        ]
        
        for user in users:
            db.session.add(user)
    
    # Create sample data products
    if not DataProduct.query.first():
        products = [
            DataProduct(
                product_id='customer-analytics',
                name='Customer Analytics Dataset',
                description='Comprehensive customer behavior and demographics data',
                category='Customer Intelligence',
                owner_team='Data Engineering',
                data_source='customer_warehouse.customers',
                schema_definition='{"customer_id": "string", "age": "int", "segment": "string"}',
                quality_score=0.92,
                price_per_query=0.05
            ),
            DataProduct(
                product_id='sales-performance',
                name='Sales Performance Metrics',
                description='Real-time sales data with performance indicators',
                category='Sales Analytics',
                owner_team='Sales Operations',
                data_source='sales_db.performance_metrics',
                schema_definition='{"date": "date", "revenue": "decimal", "units_sold": "int"}',
                quality_score=0.88,
                price_per_query=0.03
            ),
            DataProduct(
                product_id='inventory-insights',
                name='Inventory Optimization Data',
                description='Stock levels, turnover rates, and demand forecasting',
                category='Supply Chain',
                owner_team='Operations',
                data_source='inventory_system.stock_data',
                schema_definition='{"product_id": "string", "stock_level": "int", "turnover_rate": "decimal"}',
                quality_score=0.85,
                price_per_query=0.02
            )
        ]
        
        for product in products:
            db.session.add(product)
    
    db.session.commit()

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    
    with app.app_context():
        db.create_all()
        init_sample_data()
    
    print("🛒 Data Product Marketplace starting...")
    print("📊 Access the marketplace at: http://localhost:5000")
    print("🔑 API endpoints available at: http://localhost:5000/api/")
    
    app.run(debug=True, host='0.0.0.0', port=5000)