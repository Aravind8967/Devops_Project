pipeline {
    agent any

    environment {
        AWS_REGION = 'ap-south-1'
        AWS_ACCOUNT_ID = "${env.AWS_ACCOUNT_ID}"
        ECR_REPO = 'app-service'  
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

        // pushing docker image to AWS ECR
        // stage('PUSH image to ECR') {
        //     steps {
        //         withCredentials([
        //             usernamePassword(
        //                 credentialsId: 'aws-credentials',
        //                 usernameVariable: 'AWS_USERNAME',
        //                 passwordVariable: 'AWS_PASSWORD'
        //             )
        //         ]) {
        //             sh '''
        //                 echo " user_name : $AWS_USERNAME  |  user_pass : $AWS_PASSWORD"
                        
        //                 aws sts get-caller-identity --region "$AWS_REGION"
                        
        //                 aws ecr get-login-password --region "$AWS_REGION"

        //                 docker login --username AWS --password-stdin "$ECR_REGISTRY"

        //                 docker push "$IMAGE_URI:latest"
        //             '''
        //         }
        //     }
        // }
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