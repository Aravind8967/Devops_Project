pipeline {
    agent any

    environment {
        AWS_REGION = 'ap-south-1'
        AWS_ACCOUNT_ID = "${env.AWS_ACCOUNT_ID}"
        ECR_REPO = 'app-repo'  
        IMAGE_NAME = 'backend_app' 
        ECR_REGISTRY = "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"    
        IMAGE_URI = "${ECR_REGISTRY}/${ECR_REPO}"
    }

    stages {
        // to check the available backend files
        stage('Git Checkout') {
            steps {
                checkout scm
                dir('src') {
                    sh 'pwd'
                    sh 'ls -lrt'
                }

            }
        }

        stage('Docker Check') {
            steps {
                sh '''
                    docker --version
                    docker info
                '''
            }
        }

        stage('Build Docker image') {
            steps {
                dir('src') {
                    sh '''
                        docker build -t "$IMAGE_NAME:latest" .
                        docker tag "$IMAGE_NAME:latest" "$IMAGE_URI:latest"
                    '''
                }
            }
        }

        stage('Login to ECR') {
            steps {
                withCredentials([
                    usernamePassword(
                        credentialsId: 'aws-credentials',
                        usernameVariable: 'AWS_ACCESS_KEY_ID',
                        passwordVariable: 'AWS_SECRET_ACCESS_KEY'
                    )
                ]) {
                    sh '''
                        set +x
                        set -e

                        aws ecr get-login-password \
                            --region "$AWS_REGION" \
                            --no-cli-pager |
                        docker login \
                            --username AWS \
                            --password-stdin "$ECR_REGISTRY"
                    '''
                }
            }
        }
        stage('Push to ECR') {
            steps {
                sh '''
                    docker push "$IMAGE_URI:latest"
                '''
            }
        }

        stage('force deploy to ECS') {
            steps {
                sh '''
                    aws ecs update-service --cluster app-ecs-cluster \
                        --service app-service \
                        --force-new-deployment \
                        --region "$AWS_REGION"
                
                '''
            }
        }
    }

    post {
        success {
            echo 'Docker image pushed successfully!'
        }

        failure {
            echo 'Pipeline failed. Check Console Output.'
        }
    }
}