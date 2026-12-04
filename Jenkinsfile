pipeline {
    agent any

    environment {
        IMAGE_TAG = "${env.BUILD_NUMBER}"
    }

    stages {
        stage('1. Checkout Git') {
            steps {
                checkout scm
            }
        }

        stage('2. Installation & Tests Unitaires') {
            steps {
                sh '''
                    python3 -m venv .venv
                    . .venv/bin/activate
                    pip install --upgrade pip
                    pip install -r requirements.txt
                    pytest --cov=data_pipeline --cov=backend --cov=starter/api --cov-report=term-missing --cov-report=xml
                '''
            }
        }

        stage('3. Analyse Qualité SonarQube') {
            steps {
                withSonarQubeEnv('SonarQube') {
                    sh '''
                        sonar-scanner -Dsonar.projectBaseDir=.
                    '''
                }
            }
        }

        stage('4. Build des Images Docker') {
            steps {
                sh '''
                    docker build -t urban-mobility-etl:${IMAGE_TAG} -t urban-mobility-etl:latest -f data_pipeline/Dockerfile .
                    docker build -t urban-mobility-backend:${IMAGE_TAG} -t urban-mobility-backend:latest -f backend/Dockerfile .
                    docker build -t urban-mobility-frontend:${IMAGE_TAG} -t urban-mobility-frontend:latest -f frontend/Dockerfile .
                '''
            }
        }
    }

    post {
        always {
            cleanWs()
        }
    }
}