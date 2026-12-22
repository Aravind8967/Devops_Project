pipeline {
    agent any

    options {
        disableConcurrentBuilds()               // two builds must not deploy at once
        timeout(time: 30, unit: 'MINUTES')
    }

    environment {
        // AWS_ACCOUNT_ID: set in Manage Jenkins > System > Global properties
        AWS_REGION     = 'ap-south-1'
        ECR_REPO       = 'app-repo'
        ECR_REGISTRY   = "${env.AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
        IMAGE_URI      = "${ECR_REGISTRY}/${ECR_REPO}"
        IMAGE_TAG      = "build-${BUILD_NUMBER}"
        ECS_CLUSTER    = 'app-ecs-cluster'
        ECS_SERVICE    = 'app-service'
        TASK_FAMILY    = 'app-services'
        CONTAINER_NAME = 'api-cluster'
    }

    stages {
        stage('Check') {
            steps {
                sh '''
                    test -n "$AWS_ACCOUNT_ID" || { echo "AWS_ACCOUNT_ID is not set in Jenkins"; exit 1; }
                    docker info
                    aws --version
                '''
            }
        }

        stage('Build image') {
            steps {
                dir('src/backend') {   // remove this wrapper if Dockerfile is in the repo root
                    sh 'docker build -t "$IMAGE_URI:$IMAGE_TAG" .'
                }
            }
        }

        stage('Push to ECR') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'aws-credentials',
                        usernameVariable: 'AWS_ACCESS_KEY_ID',
                        passwordVariable: 'AWS_SECRET_ACCESS_KEY')]) {
                    sh '''
                        aws ecr get-login-password --region "$AWS_REGION" |
                            docker login --username AWS --password-stdin "$ECR_REGISTRY"
                        docker push "$IMAGE_URI:$IMAGE_TAG"
                    '''
                }
            }
        }

        stage('Deploy to ECS') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'aws-credentials',
                        usernameVariable: 'AWS_ACCESS_KEY_ID',
                        passwordVariable: 'AWS_SECRET_ACCESS_KEY')]) {
                    sh '''
                        set -e

                        aws ecs describe-task-definition \
                            --task-definition "$TASK_FAMILY" \
                            --region "$AWS_REGION" > current-task-def.json

                        # Keep every setting, drop read-only fields, change only the image
                        python3 -c 'import json, os; td = json.load(open("current-task-def.json"))["taskDefinition"]; [td.pop(k, None) for k in ("taskDefinitionArn", "revision", "status", "requiresAttributes", "compatibilities", "registeredAt", "registeredBy")]; [c.update(image=os.environ["IMAGE_URI"] + ":" + os.environ["IMAGE_TAG"]) for c in td["containerDefinitions"] if c["name"] == os.environ["CONTAINER_NAME"]]; json.dump(td, open("new-task-def.json", "w"))'

                        NEW_TASK_ARN=$(aws ecs register-task-definition \
                            --cli-input-json file://new-task-def.json \
                            --region "$AWS_REGION" \
                            --query 'taskDefinition.taskDefinitionArn' --output text)

                        aws ecs update-service \
                            --cluster "$ECS_CLUSTER" --service "$ECS_SERVICE" \
                            --task-definition "$NEW_TASK_ARN" \
                            --region "$AWS_REGION" > /dev/null

                        aws ecs wait services-stable \
                            --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" \
                            --region "$AWS_REGION"

                        # A rolled-back service is also "stable", so check what is really running
                        ACTIVE=$(aws ecs describe-services \
                            --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" \
                            --region "$AWS_REGION" \
                            --query "services[0].deployments[?status=='PRIMARY'].taskDefinition | [0]" \
                            --output text)

                        if [ "$ACTIVE" != "$NEW_TASK_ARN" ]; then
                            echo "Deployment failed. ECS is on $ACTIVE"
                            exit 1
                        fi
                    '''
                }
            }
        }
    }

    post {
        success { echo "${IMAGE_TAG} deployed successfully" }
        failure { echo 'Pipeline failed. Check Console Output.' }
        always {
            sh 'docker rmi "$IMAGE_URI:$IMAGE_TAG" || true'
            sh 'docker logout "$ECR_REGISTRY" || true'
        }
    }
}