pipeline {
    agent any

    environment {
        AWS_REGION     = 'ap-south-1'
        AWS_ACCOUNT_ID = "${env.AWS_ACCOUNT_ID}"
        ECR_REPO       = 'app-repo'
        IMAGE_NAME     = 'backend_app'
        ECR_REGISTRY   = "${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
        IMAGE_URI      = "${ECR_REGISTRY}/${ECR_REPO}"
        IMAGE_TAG      = "build-${BUILD_NUMBER}"
        ECS_CLUSTER    = 'app-ecs-cluster'
        ECS_SERVICE    = 'app-service'
        TASK_FAMILY    = 'app-services'
    }

    stages {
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
                        docker build -t "$IMAGE_NAME:$IMAGE_TAG" .
                        docker tag "$IMAGE_NAME:$IMAGE_TAG" "$IMAGE_URI:$IMAGE_TAG"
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
                    docker push "$IMAGE_URI:$IMAGE_TAG"
                '''
            }
        }

        stage('Deploy to ECS') {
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

                        aws ecs describe-task-definition \
                            --task-definition "$TASK_FAMILY" \
                            --region "$AWS_REGION" \
                            > current-task-def.json

                        python3 -c '
                            import json, os
                            with open("current-task-def.json") as f:
                                td = json.load(f)["taskDefinition"]
                            td["containerDefinitions"][0]["image"] = os.environ["IMAGE_URI"] + ":" + os.environ["IMAGE_TAG"]
                            new_td = {
                                "family": td["family"],
                                "networkMode": td["networkMode"],
                                "containerDefinitions": td["containerDefinitions"],
                                "requiresCompatibilities": td["requiresCompatibilities"]
                            }
                            with open("new-task-def.json", "w") as f:
                                json.dump(new_td, f)
                        '

                        NEW_TASK_ARN=$(aws ecs register-task-definition \
                            --cli-input-json file://new-task-def.json \
                            --region "$AWS_REGION" \
                            --query 'taskDefinition.taskDefinitionArn' \
                            --output text)

                        aws ecs update-service \
                            --cluster "$ECS_CLUSTER" \
                            --service "$ECS_SERVICE" \
                            --task-definition "$NEW_TASK_ARN" \
                            --region "$AWS_REGION"
                    '''
                }
            }
        }
    }

    post {
        success {
            echo "Build ${IMAGE_TAG} pushed and deployed to ECS successfully!"
        }

        failure {
            echo 'Pipeline failed. Check Console Output.'
        }
    }
}